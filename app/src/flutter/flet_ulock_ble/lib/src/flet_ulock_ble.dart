import 'package:permission_handler/permission_handler.dart';
import 'dart:async';
import 'dart:convert';
import 'dart:typed_data';
import 'package:flet/flet.dart';
import 'package:flutter/material.dart';
import 'package:flutter_blue_plus/flutter_blue_plus.dart';

const String serviceUuid = "12345678-1234-5678-1234-56789abcdef0";

const String writeUuid = "12345678-1234-5678-1234-56789abcdef1";

const String notifyUuid = "12345678-1234-5678-1234-56789abcdef2";

class FletUlockBleControl extends StatefulWidget {
  final Control control;

  const FletUlockBleControl({
    super.key,
    required this.control,
  });

  @override
  State<FletUlockBleControl> createState() => _FletUlockBleControlState();
}

class _FletUlockBleControlState extends State<FletUlockBleControl> {
  DataChannel? _channel;
  StreamSubscription<Uint8List>? _channelSubscription;

  StreamSubscription<List<ScanResult>>? _scanSubscription;
  StreamSubscription<List<int>>? _notifySubscription;
  StreamSubscription<BluetoothConnectionState>? _connectionStateSubscription;
  BluetoothDevice? _device;
  BluetoothCharacteristic? _writeCharacteristic;

  StreamSubscription<BluetoothAdapterState>? _adapterStateSubscription;
  String? _lastConnectedDeviceId;
  BluetoothAdapterState? _previousAdapterState;
  bool _autoReconnectInProgress = false;
  bool _manualDisconnect = false;
  bool _isConnecting = false;

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();

    if (_channel != null) return;

    _channel = FletBackend.of(context).openDataChannel();

    _channelSubscription = _channel!.messages.listen(
      _handlePythonMessage,
    );

    _adapterStateSubscription = FlutterBluePlus.adapterState.listen(
      (state) {
        if (state == BluetoothAdapterState.unknown) return;

        debugPrint("[U-LOCK BLE] Adapter state changed: $state");

        // Synchronize phone Bluetooth status with Python.
        if (state == BluetoothAdapterState.on) {
          _sendToPython({
            "type": "bluetooth_ready",
          });
        } else if (state == BluetoothAdapterState.off) {
          _sendToPython({
            "type": "bluetooth_off",
          });
        }

        // Detect Bluetooth OFF -> ON transition.
        final wasOff = _previousAdapterState == BluetoothAdapterState.off;
        _previousAdapterState = state;

        if (wasOff && state == BluetoothAdapterState.on) {
          debugPrint("[U-LOCK BLE] Bluetooth turned back ON!");

          if (!_manualDisconnect && _lastConnectedDeviceId != null) {
            debugPrint("[U-LOCK BLE] Starting automatic reconnection...");

            _autoReconnect();
          }
        }
      },
    );

    widget.control.triggerEvent("data_channel_open", {
      "channel_name": "ble",
      "channel_id": _channel!.id,
    });
  }

  void _sendToPython(Map<String, dynamic> message) {
    if (_channel == null) return;

    _channel!.send(
      Uint8List.fromList(
        utf8.encode(jsonEncode(message)),
      ),
    );
  }

  Future<void> _handlePythonMessage(Uint8List bytes) async {
    try {
      final message = jsonDecode(utf8.decode(bytes));
      debugPrint("[U-LOCK BLE] Received action: ${message["action"]}");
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
    } catch (e) {
      debugPrint("[U-LOCK BLE] Bluetooth check error: $e");
      debugPrintStack();

      _sendToPython({
        "type": "error",
        "message": e.toString(),
      });
    }
  }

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

      // Wait briefly if the initial state is unknown.
      if (state == BluetoothAdapterState.unknown) {
        state = await FlutterBluePlus.adapterState
            .where((value) => value != BluetoothAdapterState.unknown)
            .first
            .timeout(const Duration(seconds: 5));
      }

      debugPrint("[U-LOCK BLE] Current Bluetooth state: $state");

      // Synchronize phone Bluetooth status only when it changes.
      final previousState = _previousAdapterState;

      if (state != previousState) {
        if (state == BluetoothAdapterState.on) {
          _sendToPython({
            "type": "bluetooth_ready",
          });
        } else if (state == BluetoothAdapterState.off) {
          _sendToPython({
            "type": "bluetooth_off",
          });
        }
      }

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

      if (shouldTurnOn != true) {
        _sendToPython({
          "type": "bluetooth_off",
        });
        return;
      }

      debugPrint("[U-LOCK BLE] Requesting Bluetooth activation...");

      await FlutterBluePlus.turnOn();

      await FlutterBluePlus.adapterState
          .where((value) => value == BluetoothAdapterState.on)
          .first
          .timeout(const Duration(seconds: 60));

      debugPrint("[U-LOCK BLE] Bluetooth is now ON!");
      
    } catch (e) {
      debugPrint("[U-LOCK BLE] Bluetooth check error: $e");
      debugPrintStack();

      _sendToPython({
        "type": "error",
        "message": e.toString(),
      });
    }
  }

  Future<void> _requestBluetoothPermissions() async {
    debugPrint("[U-LOCK BLE] Requesting Bluetooth permissions...");

    final scanStatus = await Permission.bluetoothScan.request();
    debugPrint("[U-LOCK BLE] Scan permission: $scanStatus");

    final connectStatus = await Permission.bluetoothConnect.request();
    debugPrint("[U-LOCK BLE] Connect permission: $connectStatus");

    if (!scanStatus.isGranted || !connectStatus.isGranted) {
      throw Exception(
        "Bluetooth permissions denied. "
        "Please allow Nearby devices permission in Android Settings.",
      );
    }

    debugPrint("[U-LOCK BLE] Both permissions granted!");
  }

  Future<void> _scan(int timeout) async {
    try {
    final stopwatch = Stopwatch()..start();
    debugPrint('[U-LOCK BLE] Scan request received.');
    await _requestBluetoothPermissions();
    debugPrint(
        '[U-LOCK BLE] Permissions ready: ${stopwatch.elapsedMilliseconds} ms');

    if (!await FlutterBluePlus.isSupported) {
      throw Exception("Bluetooth LE is not supported");
    }

    final reportedDeviceIds = <String>{};

    _sendToPython({
      "type": "scan_started",
    });

    _scanSubscription = FlutterBluePlus.onScanResults.listen(
      (results) {
        for (final result in results) {
          final device = result.device;

          final deviceId = device.remoteId.str;
          if (!reportedDeviceIds.add(deviceId)) {
            continue;
          }

          final name = result.advertisementData.advName.isNotEmpty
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

    await FlutterBluePlus.startScan(
      timeout: Duration(seconds: timeout),
    );
    debugPrint(
        '[U-LOCK BLE] Scan started: ${stopwatch.elapsedMilliseconds} ms');

    await FlutterBluePlus.isScanning
        .where((scanning) => scanning == false)
        .first;
    debugPrint(
        '[U-LOCK BLE] Scan finished: ${stopwatch.elapsedMilliseconds} ms');

    _sendToPython({
      "type": "scan_complete",
    });
  } finally {
    await _scanSubscription?.cancel();
    _scanSubscription = null;
  }
  }

  Future<void> _autoReconnect() async {
    if (_autoReconnectInProgress ||
        _isConnecting ||
        _lastConnectedDeviceId == null ||
        _device != null) {
      return;
    }

    _autoReconnectInProgress = true;

    final targetDeviceId = _lastConnectedDeviceId!;
    StreamSubscription<List<ScanResult>>? autoScanSubscription;
    final completer = Completer<bool>();

    try {
      debugPrint(
        "[U-LOCK BLE] Searching for previously connected device: "
        "$targetDeviceId",
      );

      await _requestBluetoothPermissions();
      if (_manualDisconnect ||
          targetDeviceId != _lastConnectedDeviceId ||
          !mounted) {
        debugPrint("[U-LOCK BLE] Automatic reconnection cancelled.");
        return;
      }

      if (!await FlutterBluePlus.isSupported) {
        throw Exception("Bluetooth LE is not supported");
      }

      autoScanSubscription = FlutterBluePlus.onScanResults.listen(
        (results) {
          for (final result in results) {
            if (result.device.remoteId.str == targetDeviceId) {
              if (!completer.isCompleted) {
                completer.complete(true);
              }
              break;
            }
          }
        },
      );

      await FlutterBluePlus.startScan(
        timeout: const Duration(seconds: 15),
      );

      final found = await completer.future.timeout(
        const Duration(seconds: 15),
        onTimeout: () => false,
      );

      if (FlutterBluePlus.isScanningNow) {
        await FlutterBluePlus.stopScan();
      }

      if (found &&
          mounted &&
          !_manualDisconnect &&
          targetDeviceId == _lastConnectedDeviceId) {
        debugPrint("[U-LOCK BLE] Previous U-LOCK found. Reconnecting...");

        await _connect(targetDeviceId);
      } else {
        debugPrint("[U-LOCK BLE] Previous U-LOCK was not found.");
      }
    } catch (error) {
      debugPrint("[U-LOCK BLE] Automatic reconnection failed: $error");
    } finally {
      await autoScanSubscription?.cancel();
      _autoReconnectInProgress = false;
    }
  }

  Future<void> _cleanupCancelledConnection() async {
    await _connectionStateSubscription?.cancel();
    _connectionStateSubscription = null;

    await _notifySubscription?.cancel();
    _notifySubscription = null;

    _writeCharacteristic = null;

    try {
      await _device?.disconnect();
    } catch (error) {
      debugPrint("[U-LOCK BLE] Cancellation cleanup error: $error");
    }

    _device = null;
    debugPrint("[U-LOCK BLE] Connection cleanup completed.");
  }

  Future<void> _connect(String deviceId) async {
    if (_isConnecting) {
      debugPrint("[U-LOCK BLE] Connection already in progress.");
      return;
    }

    _isConnecting = true;
    _manualDisconnect = false;

    try {
      // Stop scanning immediately when the user selects a device.
     // Stop scanning immediately when the user selects a device.
      if (FlutterBluePlus.isScanningNow) {
        debugPrint("[U-LOCK BLE] Stopping scan before connection...");
        await FlutterBluePlus.stopScan();
      }

      if (_manualDisconnect || _device != null) {
        debugPrint("[U-LOCK BLE] Connection cancelled while stopping scan.");
        return;
      }

      await _requestBluetoothPermissions();

      if (_manualDisconnect|| _device != null) {
        debugPrint("[U-LOCK BLE] Connection cancelled during permission request.");
        return;
      }

      _device = BluetoothDevice.fromId(deviceId);

      await _device!.connect(
        license: License.nonprofit,
        timeout: const Duration(seconds: 15),
      );

      if (_manualDisconnect|| _device == null) {
        debugPrint("[U-LOCK BLE] Connection cancelled by user.");
        await _cleanupCancelledConnection();
        return;
      }

     _connectionStateSubscription =
        _device!.connectionState.listen((state) {
      debugPrint("[U-LOCK BLE] Device connection state: $state");

      if (state == BluetoothConnectionState.disconnected) {
        debugPrint("[U-LOCK BLE] Unexpected device disconnection detected.");

        _connectionStateSubscription?.cancel();
        _connectionStateSubscription = null;

        _notifySubscription?.cancel();
        _notifySubscription = null;

        _writeCharacteristic = null;
        _device = null;

        _sendToPython({
          "type": "disconnected",
        });
      }
    });

      final services = await _device!.discoverServices();

      if (_device == null || _manualDisconnect) {
        debugPrint("[U-LOCK BLE] Connection cancelled during service discovery.");
        await _cleanupCancelledConnection();
        return;
      }

      debugPrint("[U-LOCK BLE] Discovered ${services.length} services.");

      BluetoothCharacteristic? writeChar;
      BluetoothCharacteristic? notifyChar;

      for (final service in services) {
        debugPrint("[U-LOCK BLE] Service: ${service.uuid}");

        if (service.uuid != Guid(serviceUuid)) continue;

        for (final characteristic in service.characteristics) {
          debugPrint(
            "[U-LOCK BLE] Characteristic: ${characteristic.uuid}, "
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
        throw Exception("BLE write characteristic not found");
      }

      if (notifyChar == null) {
        throw Exception("BLE notification characteristic not found");
      }

      _writeCharacteristic = writeChar;

      debugPrint("[U-LOCK BLE] Notification characteristic found.");

      _notifySubscription = notifyChar.onValueReceived.listen(
        (value) {
          final notification = utf8.decode(
            value,
            allowMalformed: true,
          );

          debugPrint("[U-LOCK BLE] Notification received: $notification");

          _sendToPython({
            "type": "notification",
            "data": notification,
          });
        },
        onError: (error) {
          debugPrint("[U-LOCK BLE] Notification stream error: $error");
        },
      );

      if (_manualDisconnect || _device == null) {
        debugPrint("[U-LOCK BLE] Connection cancelled before notifications.");
        await _cleanupCancelledConnection();
        return;
      }
      await notifyChar.setNotifyValue(true);

      if (_manualDisconnect || _device == null) {
        debugPrint("[U-LOCK BLE] Connection cancelled during notification setup.");
        await _cleanupCancelledConnection();
        return;
      }

      debugPrint("[U-LOCK BLE] Notifications enabled successfully.");

      if (_manualDisconnect) {
        debugPrint("[U-LOCK BLE] Connection cancelled before completion.");
        await _cleanupCancelledConnection();
        return;
      }
      _lastConnectedDeviceId = deviceId;

      _sendToPython({
        "type": "connected",
        "device_id": deviceId,
        "device_name": _device!.platformName,
      });
    } catch (error) {
      debugPrint("[U-LOCK BLE] Connection failed: $error");
      await _connectionStateSubscription?.cancel();
      _connectionStateSubscription = null;    
      await _notifySubscription?.cancel();
      _notifySubscription = null;

      _writeCharacteristic = null;

      try {
        await _device?.disconnect();
      } catch (disconnectError) {
        debugPrint(
          "[U-LOCK BLE] Cleanup disconnect error: $disconnectError",
        );
      }

      _device = null;

      if (_manualDisconnect) {
        debugPrint("[U-LOCK BLE] Connection failure caused by manual cancellation.");
      } else {
        _sendToPython({
          "type": "connection_failed",
          "message": error.toString(),
        });
      }
    } finally {
      _isConnecting = false;
      debugPrint("[U-LOCK BLE] Connection attempt finished.");
    }
  }

  Future<void> _write(String command) async {
    try {
      if (_writeCharacteristic == null) {
        throw Exception("Not connected to a BLE device");
      }

      await _writeCharacteristic!.write(
        utf8.encode(command),
      );

      _sendToPython({
        "type": "write_success",
        "command": command,
      });
    } catch (error) {
      debugPrint("[U-LOCK BLE] Command write failed: $error");

      _sendToPython({
        "type": "write_failed",
        "command": command,
        "message": error.toString(),
      });
    }
  }

  Future<void> _disconnect() async {
    debugPrint("[U-LOCK BLE] Manual disconnection requested.");

    _manualDisconnect = true;
    _lastConnectedDeviceId = null;

    try {
      if (FlutterBluePlus.isScanningNow) {
        await FlutterBluePlus.stopScan();
      }
    } catch (error) {
      debugPrint("[U-LOCK BLE] Error stopping scan: $error");
    }

    await _cleanupCancelledConnection();

    _sendToPython({
      "type": "disconnected",
    });
  }

  @override
  void dispose() {
    _channelSubscription?.cancel();
    _scanSubscription?.cancel();
    _notifySubscription?.cancel();
    _adapterStateSubscription?.cancel();
    _channel?.close();
    _connectionStateSubscription?.cancel();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return LayoutControl(
      control: widget.control,
      child: const SizedBox.shrink(),
    );
  }
}
