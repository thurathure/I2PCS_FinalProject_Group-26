
import 'dart:async';
import 'dart:convert';
import 'dart:typed_data';

import 'package:permission_handler/permission_handler.dart';
import 'package:flet/flet.dart';
import 'package:flutter/material.dart';
import 'package:flutter_blue_plus/flutter_blue_plus.dart';

const String serviceUuid =
    "12345678-1234-5678-1234-56789abcdef0";

const String writeUuid =
    "12345678-1234-5678-1234-56789abcdef1";

const String notifyUuid =
    "12345678-1234-5678-1234-56789abcdef2";

class FletUlockBleControl extends StatefulWidget {
  final Control control;

  const FletUlockBleControl({
    super.key,
    required this.control,
  });

  @override
  State<FletUlockBleControl> createState() =>
      _FletUlockBleControlState();
}

class _FletUlockBleControlState extends State<FletUlockBleControl> {
  DataChannel? _channel;

  StreamSubscription<Uint8List>? _channelSubscription;
  StreamSubscription<List<ScanResult>>? _scanSubscription;
  StreamSubscription<List<int>>? _notifySubscription;
  StreamSubscription<BluetoothConnectionState>?
      _connectionStateSubscription;
  StreamSubscription<BluetoothAdapterState>?
      _adapterStateSubscription;

  BluetoothDevice? _device;
  BluetoothCharacteristic? _writeCharacteristic;

  String? _lastConnectedDeviceId;

  bool _isScanning = false;
  bool _isConnecting = false;
  bool _manualDisconnect = false;
  bool _autoReconnectInProgress = false;

  Completer<void>? _autoReconnectCancelCompleter;

  // ------------------------------------------------------------
  // INITIALIZATION
  // ------------------------------------------------------------

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();

    if (_channel != null) return;

    _channel = FletBackend.of(context).openDataChannel();

    _channelSubscription = _channel!.messages.listen(
      _handlePythonMessage,
    );

    _adapterStateSubscription =
        FlutterBluePlus.adapterState.listen((state) {
      if (state == BluetoothAdapterState.unknown) return;

      debugPrint("[U-LOCK BLE] Adapter state changed: $state");


      if (state == BluetoothAdapterState.on) {
        _sendToPython({
          "type": "bluetooth_ready",
        });

        if (!_manualDisconnect &&
            _lastConnectedDeviceId != null) {
          debugPrint(
            "[U-LOCK BLE] Bluetooth restored. "
            "Checking automatic reconnection...",
          );

          _autoReconnect();
        }
      } else if (state == BluetoothAdapterState.off) {
        _sendToPython({
          "type": "bluetooth_off",
        });

        // Clear stale connection references while preserving
        // the previously connected device ID.
        unawaited(_handleBluetoothOff());
      }
    });

    widget.control.triggerEvent("data_channel_open", {
      "channel_name": "ble",
      "channel_id": _channel!.id,
    });
  }

  // ------------------------------------------------------------
  // PYTHON COMMUNICATION
  // ------------------------------------------------------------

  void _sendToPython(Map<String, dynamic> message) {
    if (_channel == null || !mounted) return;

    _channel!.send(
      Uint8List.fromList(
        utf8.encode(jsonEncode(message)),
      ),
    );
  }

  Future<void> _handlePythonMessage(Uint8List bytes) async {
    try {
      final message = jsonDecode(utf8.decode(bytes));

      debugPrint(
        "[U-LOCK BLE] Received action: ${message["action"]}",
      );

      switch (message["action"]) {
        case "check_bluetooth":
          await _checkBluetooth();
          break;

        case "scan":
          await _scan(message["timeout"] ?? 10);
          break;

        case "connect":
          await _connect(message["device_id"]);
          break;

        case "disconnect":
          await _disconnect();
          break;

        case "write":
          await _write(message["command"]);
          break;
      }
    } catch (error) {
      debugPrint("[U-LOCK BLE] Message handling error: $error");
      debugPrintStack();

      _sendToPython({
        "type": "error",
        "message": error.toString(),
      });
    }
  }

  // ------------------------------------------------------------
  // BLUETOOTH STATUS
  // ------------------------------------------------------------

  Future<void> _checkBluetooth() async {
    debugPrint("[U-LOCK BLE] Checking Bluetooth state...");

    try {
      final supported = await FlutterBluePlus.isSupported;

      if (!supported) {
        _sendToPython({
          "type": "bluetooth_unsupported",
          "message": "This phone does not support Bluetooth.",
        });
        return;
      }

      var state = FlutterBluePlus.adapterStateNow;

      if (state == BluetoothAdapterState.unknown) {
        state = await FlutterBluePlus.adapterState
            .where(
              (value) =>
                  value != BluetoothAdapterState.unknown,
            )
            .first
            .timeout(const Duration(seconds: 5));
      }

      debugPrint("[U-LOCK BLE] Current Bluetooth state: $state");


      // Bluetooth is already ON. Do not show the activation dialog.
      if (state == BluetoothAdapterState.on) {
        _sendToPython({
          "type": "bluetooth_ready",
        });
        return;
      }

      if (state != BluetoothAdapterState.off) {
        return;
      }

      _sendToPython({
        "type": "bluetooth_off",
      });

      if (!mounted) return;

      final shouldTurnOn = await showDialog<bool>(
        context: context,
        barrierDismissible: false,
        builder: (dialogContext) {
          return AlertDialog(
            title: const Text("Bluetooth is turned off"),
            content: const Text(
              "Bluetooth is required to use U-Lock. "
              "Would you like to turn it on?",
            ),
            actions: [
              TextButton(
                onPressed: () {
                  Navigator.pop(dialogContext, false);
                },
                child: const Text("Cancel"),
              ),
              ElevatedButton(
                onPressed: () {
                  Navigator.pop(dialogContext, true);
                },
                child: const Text("Turn on Bluetooth"),
              ),
            ],
          );
        },
      );

      if (!mounted) return;

      if (shouldTurnOn != true) {
        _sendToPython({
          "type": "bluetooth_off",
        });
        return;
      }

      debugPrint("[U-LOCK BLE] Requesting Bluetooth activation...");

      await FlutterBluePlus.turnOn();

      await FlutterBluePlus.adapterState
          .where(
            (value) => value == BluetoothAdapterState.on,
          )
          .first
          .timeout(const Duration(seconds: 60));

      debugPrint("[U-LOCK BLE] Bluetooth is now ON!");
    } catch (error) {
      debugPrint("[U-LOCK BLE] Bluetooth check error: $error");

      _sendToPython({
        "type": "error",
        "message": error.toString(),
      });
    }
  }

  // ------------------------------------------------------------
  // BLUETOOTH PERMISSIONS
  // ------------------------------------------------------------

  Future<void> _requestBluetoothPermissions() async {
    debugPrint("[U-LOCK BLE] Requesting Bluetooth permissions...");

    final scanStatus =
        await Permission.bluetoothScan.request();

    debugPrint("[U-LOCK BLE] Scan permission: $scanStatus");

    final connectStatus =
        await Permission.bluetoothConnect.request();

    debugPrint(
      "[U-LOCK BLE] Connect permission: $connectStatus",
    );

    if (!scanStatus.isGranted || !connectStatus.isGranted) {
      throw Exception(
        "Bluetooth permissions denied. "
        "Please allow Nearby devices permission "
        "in Android Settings.",
      );
    }

    debugPrint("[U-LOCK BLE] Both permissions granted!");
  }

  // ------------------------------------------------------------
  // BLE SCANNING
  // ------------------------------------------------------------

  Future<void> _scan(dynamic requestedTimeout) async {
    if (_isScanning ||
        _isConnecting ||
        _autoReconnectInProgress) {
      debugPrint("[U-LOCK BLE] Scanner is currently busy.");
      return;
    }

    final timeoutSeconds = int.tryParse(
          requestedTimeout.toString(),
        ) ??
        10;

    final scanDuration = timeoutSeconds.clamp(1, 30);

    final stopwatch = Stopwatch()..start();

    _isScanning = true;

    bool scanStarted = false;

    try {
      debugPrint("[U-LOCK BLE] Scan request received.");

      await _requestBluetoothPermissions();

      debugPrint(
        "[U-LOCK BLE] Permissions ready: "
        "${stopwatch.elapsedMilliseconds} ms",
      );

      if (!mounted) return;

      if (!await FlutterBluePlus.isSupported) {
        throw Exception("Bluetooth LE is not supported");
      }

      if (FlutterBluePlus.isScanningNow) {
        throw Exception("Another BLE scan is already running");
      }

      final reportedDeviceIds = <String>{};

      _scanSubscription =
          FlutterBluePlus.onScanResults.listen(
        (results) {
          for (final result in results) {
            final device = result.device;
            final deviceId = device.remoteId.str;

            if (!reportedDeviceIds.add(deviceId)) {
              continue;
            }

            final name =
                result.advertisementData.advName.isNotEmpty
                    ? result.advertisementData.advName
                    : device.platformName;

            _sendToPython({
              "type": "device_found",
              "name": name,
              "device_id": deviceId,
              "rssi": result.rssi,
            });
          }
        },
      );

      _sendToPython({
        "type": "scan_started",
      });

      scanStarted = true;

      await FlutterBluePlus.startScan(
        timeout: Duration(seconds: scanDuration),
      );

      debugPrint(
        "[U-LOCK BLE] Scan started: "
        "${stopwatch.elapsedMilliseconds} ms",
      );

      await FlutterBluePlus.isScanning
          .where((scanning) => !scanning)
          .first
          .timeout(
            Duration(seconds: scanDuration + 5),
          );

      debugPrint(
        "[U-LOCK BLE] Scan finished: "
        "${stopwatch.elapsedMilliseconds} ms",
      );
    } finally {
      if (FlutterBluePlus.isScanningNow) {
        try {
          await FlutterBluePlus.stopScan();
        } catch (error) {
          debugPrint(
            "[U-LOCK BLE] Scan cleanup error: $error",
          );
        }
      }

      await _scanSubscription?.cancel();
      _scanSubscription = null;

      _isScanning = false;

      if (scanStarted) {
        _sendToPython({
          "type": "scan_complete",
        });
      }
    }
  }

  // ------------------------------------------------------------
  // AUTOMATIC RECONNECTION
  // ------------------------------------------------------------

  Future<void> _autoReconnect() async {
    if (_autoReconnectInProgress ||
        _isConnecting ||
        _isScanning ||
        _lastConnectedDeviceId == null ||
        _device != null ||
        _manualDisconnect) {
      return;
    }

    _autoReconnectInProgress = true;

    final targetDeviceId = _lastConnectedDeviceId!;

    StreamSubscription<List<ScanResult>>?
        autoScanSubscription;

    final foundCompleter = Completer<bool>();
    final cancelCompleter = Completer<void>();

    _autoReconnectCancelCompleter = cancelCompleter;

    try {
      debugPrint(
        "[U-LOCK BLE] Searching for previous device: "
        "$targetDeviceId",
      );

      await _requestBluetoothPermissions();

      if (_manualDisconnect ||
          targetDeviceId != _lastConnectedDeviceId ||
          !mounted) {
        debugPrint(
          "[U-LOCK BLE] Automatic reconnection cancelled.",
        );
        return;
      }

      if (!await FlutterBluePlus.isSupported) {
        throw Exception("Bluetooth LE is not supported");
      }

      if (FlutterBluePlus.isScanningNow) {
        debugPrint(
          "[U-LOCK BLE] Another scan is already running.",
        );
        return;
      }

      autoScanSubscription =
          FlutterBluePlus.onScanResults.listen(
        (results) {
          for (final result in results) {
            if (result.device.remoteId.str ==
                targetDeviceId) {
              if (!foundCompleter.isCompleted) {
                foundCompleter.complete(true);
              }
              break;
            }
          }
        },
      );

      await FlutterBluePlus.startScan(
        timeout: const Duration(seconds: 15),
      );

      final found = await Future.any<bool>([
        foundCompleter.future.timeout(
          const Duration(seconds: 15),
          onTimeout: () => false,
        ),
        cancelCompleter.future.then((_) => false),
      ]);

      if (FlutterBluePlus.isScanningNow) {
        await FlutterBluePlus.stopScan();
      }

      if (found &&
          mounted &&
          !_manualDisconnect &&
          targetDeviceId == _lastConnectedDeviceId) {
        debugPrint(
          "[U-LOCK BLE] Previous U-LOCK found. Reconnecting...",
        );

        await _connect(targetDeviceId);
      } else {
        debugPrint(
          "[U-LOCK BLE] Previous U-LOCK was not found "
          "or reconnection was cancelled.",
        );
      }
    } catch (error) {
      debugPrint(
        "[U-LOCK BLE] Automatic reconnection failed: $error",
      );
    } finally {
      if (FlutterBluePlus.isScanningNow) {
        try {
          await FlutterBluePlus.stopScan();
        } catch (error) {
          debugPrint(
            "[U-LOCK BLE] Automatic scan cleanup error: $error",
          );
        }
      }

      await autoScanSubscription?.cancel();

      if (identical(
        _autoReconnectCancelCompleter,
        cancelCompleter,
      )) {
        _autoReconnectCancelCompleter = null;
      }

      _autoReconnectInProgress = false;
    }
  }

  // ------------------------------------------------------------
  // CONNECTION CLEANUP
  // ------------------------------------------------------------

  Future<void> _cleanupCancelledConnection() async {
    // Clear references immediately so no new command can use them.
    final oldDevice = _device;
    _device = null;

    _writeCharacteristic = null;

    final oldConnectionSubscription =
        _connectionStateSubscription;

    _connectionStateSubscription = null;

    final oldNotifySubscription = _notifySubscription;
    _notifySubscription = null;

    await oldConnectionSubscription?.cancel();
    await oldNotifySubscription?.cancel();

    try {
      await oldDevice?.disconnect();
    } catch (error) {
      debugPrint(
        "[U-LOCK BLE] Connection cleanup error: $error",
      );
    }

    debugPrint(
      "[U-LOCK BLE] Connection cleanup completed.",
    );
  }

  Future<void> _handleBluetoothOff() async {
    debugPrint(
      "[U-LOCK BLE] Clearing connection after Bluetooth OFF.",
    );

    await _cleanupCancelledConnection();
  }

  // ------------------------------------------------------------
  // BLE CONNECTION
  // ------------------------------------------------------------

  Future<void> _connect(String deviceId) async {
    if (_isConnecting) {
      debugPrint(
        "[U-LOCK BLE] Connection already in progress.",
      );
      return;
    }

    if (_device != null) {
      debugPrint(
        "[U-LOCK BLE] A device is already assigned.",
      );
      return;
    }

    _isConnecting = true;
    _manualDisconnect = false;

    try {
      // Stop an active scan immediately.
      if (FlutterBluePlus.isScanningNow) {
        debugPrint(
          "[U-LOCK BLE] Stopping scan before connection...",
        );

        await FlutterBluePlus.stopScan();
      }

      if (_manualDisconnect || !mounted) {
        debugPrint(
          "[U-LOCK BLE] Connection cancelled before permissions.",
        );
        return;
      }

      await _requestBluetoothPermissions();

      if (_manualDisconnect || !mounted) {
        debugPrint(
          "[U-LOCK BLE] Connection cancelled during permissions.",
        );
        return;
      }

      _device = BluetoothDevice.fromId(deviceId);

      final device = _device!;

      debugPrint(
        "[U-LOCK BLE] Connecting to $deviceId...",
      );

      await device.connect(
        license: License.nonprofit,
        timeout: const Duration(seconds: 15),
      );

      if (_manualDisconnect ||
          !mounted ||
          _device == null) {
        debugPrint(
          "[U-LOCK BLE] Connection cancelled by user.",
        );

        await _cleanupCancelledConnection();
        return;
      }

      _connectionStateSubscription =
          device.connectionState.listen((state) {
        debugPrint(
          "[U-LOCK BLE] Device connection state: $state",
        );

        if (state == BluetoothConnectionState.disconnected) {
          debugPrint(
            "[U-LOCK BLE] Unexpected disconnection detected.",
          );

          // Only clean up if this is still the active device.
          if (!identical(_device, device)) return;

          _device = null;
          _writeCharacteristic = null;

          _notifySubscription?.cancel();
          _notifySubscription = null;

          _connectionStateSubscription?.cancel();
          _connectionStateSubscription = null;

          _sendToPython({
            "type": "disconnected",
          });
        }
      });

      final services = await device.discoverServices();

      if (_manualDisconnect ||
          !mounted ||
          _device == null) {
        debugPrint(
          "[U-LOCK BLE] Connection cancelled during discovery.",
        );

        await _cleanupCancelledConnection();
        return;
      }

      debugPrint(
        "[U-LOCK BLE] Discovered ${services.length} services.",
      );

      BluetoothCharacteristic? writeChar;
      BluetoothCharacteristic? notifyChar;

      for (final service in services) {
        debugPrint(
          "[U-LOCK BLE] Service: ${service.uuid}",
        );

        if (service.uuid != Guid(serviceUuid)) {
          continue;
        }

        for (final characteristic
            in service.characteristics) {
          debugPrint(
            "[U-LOCK BLE] Characteristic: "
            "${characteristic.uuid}, "
            "Properties: ${characteristic.properties}",
          );

          if (characteristic.uuid == Guid(writeUuid)) {
            writeChar = characteristic;
          }

          if (characteristic.uuid == Guid(notifyUuid)) {
            notifyChar = characteristic;
          }
        }
      }

      if (writeChar == null) {
        throw Exception(
          "BLE write characteristic not found",
        );
      }

      if (notifyChar == null) {
        throw Exception(
          "BLE notification characteristic not found",
        );
      }

      _writeCharacteristic = writeChar;

      debugPrint(
        "[U-LOCK BLE] Notification characteristic found.",
      );

      _notifySubscription =
          notifyChar.onValueReceived.listen(
        (value) {
          final notification = utf8.decode(
            value,
            allowMalformed: true,
          );

          debugPrint(
            "[U-LOCK BLE] Notification received: $notification",
          );

          _sendToPython({
            "type": "notification",
            "data": notification,
          });
        },
        onError: (error) {
          debugPrint(
            "[U-LOCK BLE] Notification stream error: $error",
          );
        },
      );

      if (_manualDisconnect ||
          !mounted ||
          _device == null) {
        await _cleanupCancelledConnection();
        return;
      }

      await notifyChar.setNotifyValue(true);

      if (_manualDisconnect ||
          !mounted ||
          _device == null) {
        debugPrint(
          "[U-LOCK BLE] Connection cancelled during notification setup.",
        );

        await _cleanupCancelledConnection();
        return;
      }

      debugPrint(
        "[U-LOCK BLE] Notifications enabled successfully.",
      );

      _lastConnectedDeviceId = deviceId;

      _sendToPython({
        "type": "connected",
        "device_id": deviceId,
        "device_name": device.platformName,
      });

      debugPrint(
        "[U-LOCK BLE] Connection completed successfully.",
      );
    } catch (error) {
      debugPrint(
        "[U-LOCK BLE] Connection failed: $error",
      );

      await _cleanupCancelledConnection();

      if (_manualDisconnect) {
        debugPrint(
          "[U-LOCK BLE] Failure caused by manual cancellation.",
        );
      } else {
        _sendToPython({
          "type": "connection_failed",
          "message": error.toString(),
        });
      }
    } finally {
      _isConnecting = false;

      debugPrint(
        "[U-LOCK BLE] Connection attempt finished.",
      );
    }
  }

  // ------------------------------------------------------------
  // BLE COMMAND WRITING
  // ------------------------------------------------------------

  Future<void> _write(String command) async {
    final characteristic = _writeCharacteristic;

    if (characteristic == null ||
        _device == null ||
        _manualDisconnect) {
      _sendToPython({
        "type": "write_failed",
        "command": command,
        "message": "Not connected to a BLE device",
      });
      return;
    }

    try {
      await characteristic.write(
        utf8.encode(command),
      );

      // Do not report success if the device was disconnected
      // while the write operation was in progress.
      if (_device == null ||
          _manualDisconnect ||
          !identical(
            characteristic,
            _writeCharacteristic,
          )) {
        throw Exception(
          "Connection was lost during command writing",
        );
      }

      debugPrint(
        "[U-LOCK BLE] Command sent successfully: $command",
      );

      _sendToPython({
        "type": "write_success",
        "command": command,
      });
    } catch (error) {
      debugPrint(
        "[U-LOCK BLE] Command write failed: $error",
      );

      _sendToPython({
        "type": "write_failed",
        "command": command,
        "message": error.toString(),
      });
    }
  }

  // ------------------------------------------------------------
  // MANUAL DISCONNECTION
  // ------------------------------------------------------------

  Future<void> _disconnect() async {
    debugPrint(
      "[U-LOCK BLE] Manual disconnection requested.",
    );

    _manualDisconnect = true;
    _lastConnectedDeviceId = null;

    // Cancel an automatic reconnection immediately.
    final cancelCompleter =
        _autoReconnectCancelCompleter;

    if (cancelCompleter != null &&
        !cancelCompleter.isCompleted) {
      cancelCompleter.complete();
    }

    // Stop any active scan.
    try {
      if (FlutterBluePlus.isScanningNow) {
        await FlutterBluePlus.stopScan();
      }
    } catch (error) {
      debugPrint(
        "[U-LOCK BLE] Error stopping scan: $error",
      );
    }

    await _cleanupCancelledConnection();

    _sendToPython({
      "type": "disconnected",
    });

    debugPrint(
      "[U-LOCK BLE] Manual disconnection completed.",
    );
  }

  // ------------------------------------------------------------
  // DISPOSAL
  // ------------------------------------------------------------

  Future<void> _disposeBle() async {
    await _channelSubscription?.cancel();
    await _scanSubscription?.cancel();
    await _connectionStateSubscription?.cancel();
    await _notifySubscription?.cancel();
    await _adapterStateSubscription?.cancel();

    try {
      if (FlutterBluePlus.isScanningNow) {
        await FlutterBluePlus.stopScan();
      }
    } catch (error) {
      debugPrint(
        "[U-LOCK BLE] Dispose scan cleanup error: $error",
      );
    }

    await _cleanupCancelledConnection();

    _channel?.close();
  }

  @override
  void dispose() {
    _manualDisconnect = true;

    final cancelCompleter =
        _autoReconnectCancelCompleter;

    if (cancelCompleter != null &&
        !cancelCompleter.isCompleted) {
      cancelCompleter.complete();
    }

    unawaited(_disposeBle());

    super.dispose();
  }

  // ------------------------------------------------------------
  // WIDGET
  // ------------------------------------------------------------

  @override
  Widget build(BuildContext context) {
    return LayoutControl(
      control: widget.control,
      child: const SizedBox.shrink(),
    );
  }
}
