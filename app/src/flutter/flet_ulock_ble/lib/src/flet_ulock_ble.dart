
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

class _FletUlockBleControlState
    extends State<FletUlockBleControl> {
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
  Completer<void>? _autoReconnectFinishedCompleter;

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

      debugPrint(
        "[U-LOCK BLE] Adapter state changed: $state",
      );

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

          unawaited(_autoReconnect());
        }
      } else if (state == BluetoothAdapterState.off) {
        _sendToPython({
          "type": "bluetooth_off",
        });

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

  Future<void> _handlePythonMessage(
    Uint8List bytes,
  ) async {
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
          await _scan(message["timeout"] ?? 3);
          break;

        case "connect":
          await _connect(message["device_id"] as String);
          break;

        case "disconnect":
          await _disconnect();
          break;

        case "write":
          await _write(message["command"] as String);
          break;
      }
    } catch (error) {
      debugPrint(
        "[U-LOCK BLE] Message handling error: $error",
      );
      debugPrintStack();

      _sendToPython({
        "type": "error",
        "message": error.toString(),
      });
    }
  }

  // ------------------------------------------------------------
  // LOCK STATE COMMUNICATION
  // ------------------------------------------------------------

  void _forwardLockState(
    List<int> value, {
    required String source,
  }) {
    final state = utf8
        .decode(value, allowMalformed: true)
        .trim()
        .toUpperCase();

    if (state != "LOCKED" && state != "UNLOCKED") {
      debugPrint(
        "[U-LOCK BLE] Invalid lock state from $source: $state",
      );
      return;
    }

    debugPrint(
      "[U-LOCK BLE] Lock state from $source: $state",
    );

    _sendToPython({
      "type": "notification",
      "data": state,
    });
  }

  // ------------------------------------------------------------
  // BLUETOOTH STATUS
  // ------------------------------------------------------------

  Future<void> _checkBluetooth() async {
    debugPrint(
      "[U-LOCK BLE] Checking Bluetooth state...",
    );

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

      debugPrint(
        "[U-LOCK BLE] Current Bluetooth state: $state",
      );

      if (state == BluetoothAdapterState.on) {
        _sendToPython({
          "type": "bluetooth_ready",
        });
        return;
      }

      if (state != BluetoothAdapterState.off) return;

      _sendToPython({
        "type": "bluetooth_off",
      });

      if (!mounted) return;

      final bool shouldTurnOn =
        await showDialog<bool>(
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
        ) ??
        false;

      if (!mounted) return;

      if (!shouldTurnOn) {
        _sendToPython({
          "type": "bluetooth_off",
        });
        return;
      }

      debugPrint(
        "[U-LOCK BLE] Requesting Bluetooth activation...",
      );

      await FlutterBluePlus.turnOn();

      await FlutterBluePlus.adapterState
          .where(
            (value) => value == BluetoothAdapterState.on,
          )
          .first
          .timeout(const Duration(seconds: 60));

      debugPrint(
        "[U-LOCK BLE] Bluetooth is now ON!",
      );
    } catch (error, stackTrace) {
      debugPrint(
        "[U-LOCK BLE] Bluetooth check error: $error",
      );

      debugPrintStack(stackTrace: stackTrace);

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
    debugPrint(
      "[U-LOCK BLE] Requesting Bluetooth permissions...",
    );

    final scanStatus =
        await Permission.bluetoothScan.request();

    debugPrint(
      "[U-LOCK BLE] Scan permission: $scanStatus",
    );

    final connectStatus =
        await Permission.bluetoothConnect.request();

    debugPrint(
      "[U-LOCK BLE] Connect permission: $connectStatus",
    );

    if (!scanStatus.isGranted ||
        !connectStatus.isGranted) {
      throw Exception(
        "Bluetooth permissions denied. "
        "Please allow Nearby devices permission "
        "in Android Settings.",
      );
    }

    debugPrint(
      "[U-LOCK BLE] Both permissions granted!",
    );
  }

  // ------------------------------------------------------------
  // BLE SCANNING
  // ------------------------------------------------------------

  Future<void> _scan(dynamic requestedTimeout) async {
    if (_isScanning ||
        _isConnecting ||
        _autoReconnectInProgress) {
      debugPrint(
        "[U-LOCK BLE] Scanner is currently busy.",
      );
      return;
    }

    const int maxDevices = 10;
    const int maxScanSeconds = 3;

    final requestedSeconds =
        int.tryParse(requestedTimeout.toString()) ??
            maxScanSeconds;

    final scanDuration =
        requestedSeconds.clamp(1, maxScanSeconds);

    final stopwatch = Stopwatch()..start();

    _isScanning = true;

    bool scanStarted = false;
    bool deviceLimitReached = false;

    final reportedDeviceIds = <String>{};

    Future<void> stopScanSafely() async {
      try {
        if (FlutterBluePlus.isScanningNow) {
          await FlutterBluePlus.stopScan();
        }
      } catch (error) {
        debugPrint(
          "[U-LOCK BLE] Scan stop error: $error",
        );
      }
    }

    try {
      debugPrint(
        "[U-LOCK BLE] Scan request received. "
        "Limit: $maxDevices devices, "
        "Timeout: ${scanDuration}s",
      );

      await _requestBluetoothPermissions();

      if (!mounted) return;

      debugPrint(
        "[U-LOCK BLE] Permissions ready: "
        "${stopwatch.elapsedMilliseconds} ms",
      );

      if (!await FlutterBluePlus.isSupported) {
        throw Exception(
          "Bluetooth LE is not supported",
        );
      }

      if (FlutterBluePlus.isScanningNow) {
        throw Exception(
          "Another BLE scan is already running",
        );
      }

      _scanSubscription =
          FlutterBluePlus.onScanResults.listen(
        (results) {
          for (final result in results) {
            if (deviceLimitReached) break;

            final device = result.device;
            final deviceId = device.remoteId.str;

            if (reportedDeviceIds.contains(deviceId)) {
              continue;
            }

            final name =
                result.advertisementData.advName.isNotEmpty
                    ? result.advertisementData.advName
                    : device.platformName;

            if (!name.toUpperCase().contains("U-LOCK")) {
              continue;
            }

            reportedDeviceIds.add(deviceId);

            debugPrint(
              "[U-LOCK BLE] Device "
              "${reportedDeviceIds.length}/$maxDevices: "
              "${name.isNotEmpty ? name : 'Unnamed'} "
              "| $deviceId | ${result.rssi} dBm",
            );

            _sendToPython({
              "type": "device_found",
              "name": name,
              "device_id": deviceId,
              "rssi": result.rssi,
            });

            if (reportedDeviceIds.length >= maxDevices) {
              deviceLimitReached = true;

              debugPrint(
                "[U-LOCK BLE] Maximum device limit reached. "
                "Stopping scan immediately.",
              );

              unawaited(stopScanSafely());
              break;
            }
          }
        },
        onError: (error) {
          debugPrint(
            "[U-LOCK BLE] Scan stream error: $error",
          );

          _sendToPython({
            "type": "error",
            "message": error.toString(),
          });

          unawaited(stopScanSafely());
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

      if (FlutterBluePlus.isScanningNow) {
        await FlutterBluePlus.isScanning
            .where((scanning) => !scanning)
            .first
            .timeout(
              Duration(seconds: scanDuration + 3),
            );
      }

      debugPrint(
        "[U-LOCK BLE] Scan finished: "
        "${stopwatch.elapsedMilliseconds} ms | "
        "Devices found: ${reportedDeviceIds.length}",
      );
    } catch (error) {
      debugPrint(
        "[U-LOCK BLE] Scan failed: $error",
      );

      _sendToPython({
        "type": "error",
        "message": error.toString(),
      });
    } finally {
      await stopScanSafely();

      await _scanSubscription?.cancel();
      _scanSubscription = null;

      _isScanning = false;

      stopwatch.stop();

      if (scanStarted) {
        _sendToPython({
          "type": "scan_complete",
        });
      }

      debugPrint(
        "[U-LOCK BLE] Scan cleanup completed. "
        "Total devices: ${reportedDeviceIds.length} | "
        "Elapsed: ${stopwatch.elapsedMilliseconds} ms",
      );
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
        _manualDisconnect ||
        FlutterBluePlus.adapterStateNow !=
            BluetoothAdapterState.on) {
      return;
    }

    _autoReconnectInProgress = true;

    final targetDeviceId = _lastConnectedDeviceId!;

    final foundCompleter = Completer<bool>();
    final cancelCompleter = Completer<void>();
    final finishedCompleter = Completer<void>();

    StreamSubscription<List<ScanResult>>?
        autoScanSubscription;

    _autoReconnectCancelCompleter = cancelCompleter;
    _autoReconnectFinishedCompleter = finishedCompleter;

    try {
      debugPrint(
        "[U-LOCK BLE] Searching for previous device: "
        "$targetDeviceId",
      );

      await _requestBluetoothPermissions();

      if (_manualDisconnect ||
          targetDeviceId != _lastConnectedDeviceId ||
          !mounted) {
        return;
      }

      if (!await FlutterBluePlus.isSupported) {
        throw Exception(
          "Bluetooth LE is not supported",
        );
      }

      if (FlutterBluePlus.adapterStateNow !=
          BluetoothAdapterState.on) {
        return;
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
          "[U-LOCK BLE] Previous U-LOCK found. "
          "Reconnecting...",
        );

        await _connect(
          targetDeviceId,
          isAutoReconnect: true,
        );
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

      if (identical(
        _autoReconnectFinishedCompleter,
        finishedCompleter,
      )) {
        _autoReconnectFinishedCompleter = null;
      }

      _autoReconnectInProgress = false;

      if (!finishedCompleter.isCompleted) {
        finishedCompleter.complete();
      }
    }
  }

  // ------------------------------------------------------------
  // CONNECTION CLEANUP
  // ------------------------------------------------------------

  Future<void> _cleanupCancelledConnection() async {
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

  Future<void> _connect(
    String deviceId, {
    bool isAutoReconnect = false,
  }) async {
    if (!isAutoReconnect && _autoReconnectInProgress) {
      debugPrint(
        "[U-LOCK BLE] Cancelling automatic reconnection "
        "for manual device selection.",
      );

      _manualDisconnect = true;

      final cancelCompleter =
          _autoReconnectCancelCompleter;

      if (cancelCompleter != null &&
          !cancelCompleter.isCompleted) {
        cancelCompleter.complete();
      }

      final finishedCompleter =
          _autoReconnectFinishedCompleter;

      if (finishedCompleter != null) {
        await finishedCompleter.future;
      }
    }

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
          !identical(_device, device)) {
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

        if (state != BluetoothConnectionState.disconnected) {
          return;
        }

        if (!identical(_device, device)) return;

        debugPrint(
          "[U-LOCK BLE] Unexpected disconnection detected.",
        );

        _device = null;
        _writeCharacteristic = null;

        final notifySubscription = _notifySubscription;
        _notifySubscription = null;

        final connectionSubscription =
            _connectionStateSubscription;
        _connectionStateSubscription = null;

        unawaited(
          notifySubscription?.cancel() ??
              Future<void>.value(),
        );

        unawaited(
          connectionSubscription?.cancel() ??
              Future<void>.value(),
        );

        _sendToPython({
          "type": "disconnected",
        });

        if (!_manualDisconnect &&
            _lastConnectedDeviceId == device.remoteId.str &&
            FlutterBluePlus.adapterStateNow ==
                BluetoothAdapterState.on) {
          debugPrint(
            "[U-LOCK BLE] Attempting automatic reconnection...",
          );

          unawaited(_autoReconnect());
        }
      });

      final services = await device.discoverServices();

      if (_manualDisconnect ||
          !mounted ||
          !identical(_device, device)) {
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
          if (!identical(_device, device)) return;

          _forwardLockState(
            value,
            source: "notification",
          );
        },
        onError: (error) {
          debugPrint(
            "[U-LOCK BLE] Notification stream error: $error",
          );
        },
      );

      if (_manualDisconnect ||
          !mounted ||
          !identical(_device, device)) {
        await _cleanupCancelledConnection();
        return;
      }

      await notifyChar.setNotifyValue(true);

      if (_manualDisconnect ||
          !mounted ||
          !identical(_device, device)) {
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

      // Read the current lock state after connection.
      try {
        debugPrint(
          "[U-LOCK BLE] Reading initial lock state...",
        );

        final initialValue = await notifyChar.read();

        if (initialValue.isNotEmpty &&
            identical(_device, device)) {
          _forwardLockState(
            initialValue,
            source: "initial read",
          );
        } else {
          debugPrint(
            "[U-LOCK BLE] Initial lock state is empty.",
          );
        }
      } catch (error) {
        debugPrint(
          "[U-LOCK BLE] Could not read initial lock state: $error",
        );
      }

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

    if (command != "LOCK" && command != "UNLOCK") {
      _sendToPython({
        "type": "write_failed",
        "command": command,
        "message": "Invalid lock command",
      });
      return;
    }

    try {
      await characteristic.write(
        utf8.encode(command),
      );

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

    final cancelCompleter =
        _autoReconnectCancelCompleter;

    if (cancelCompleter != null &&
        !cancelCompleter.isCompleted) {
      cancelCompleter.complete();
    }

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

    final cancelCompleter =
        _autoReconnectCancelCompleter;

    if (cancelCompleter != null &&
        !cancelCompleter.isCompleted) {
      cancelCompleter.complete();
    }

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
    _channel = null;
  }

  @override
  void dispose() {
    _manualDisconnect = true;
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
