
#include <BLEDevice.h>
#include <BLEServer.h>
#include <BLEUtils.h>
#include <BLE2902.h>

// Solenoid control pin
#define SOLENOID_PIN 4

// U-Lock BLE configuration
#define DEVICE_NAME "U-Lock"

#define SERVICE_UUID        "12345678-1234-5678-1234-56789abcdef0"
#define WRITE_CHARACTERISTIC_UUID "12345678-1234-5678-1234-56789abcdef1"
#define NOTIFY_CHARACTERISTIC_UUID "12345678-1234-5678-1234-56789abcdef2"

BLECharacteristic *pNotifyCharacteristic;

bool isLocked = true;

// Send status notification to the phone
void sendStatus(const char* status) {
  pNotifyCharacteristic->setValue(status);
  pNotifyCharacteristic->notify();

  Serial.print("Notification sent: ");
  Serial.println(status);
}

// Handle commands received from the phone
class CommandCallbacks : public BLECharacteristicCallbacks {

  void onWrite(BLECharacteristic *pCharacteristic) override {

  String command = pCharacteristic->getValue();

  command.trim();
  command.toUpperCase();

    command.trim();
    command.toUpperCase();

    Serial.print("Received command: ");
    Serial.println(command);

    if (command == "LOCK") {

      // Solenoid OFF: spring returns to locked position
      digitalWrite(SOLENOID_PIN, LOW);
      isLocked = true;

      Serial.println("U-LOCK: LOCKED");
      sendStatus("LOCKED");

    }

    else if (command == "UNLOCK") {

      // Solenoid ON: activates unlocking mechanism
      digitalWrite(SOLENOID_PIN, HIGH);
      isLocked = false;

      Serial.println("U-LOCK: UNLOCKED");
      sendStatus("UNLOCKED");

    }

    else {
      Serial.println("Unknown command!");
    }
  }
};

// Handle BLE disconnection
class ServerCallbacks : public BLEServerCallbacks {

  void onDisconnect(BLEServer *pServer) override {
    Serial.println("Phone disconnected. Restarting advertising...");
    BLEDevice::startAdvertising();
  }
};

void setup() {

  Serial.begin(115200);

  // Initialize solenoid
  pinMode(SOLENOID_PIN, OUTPUT);
  digitalWrite(SOLENOID_PIN, LOW);

  isLocked = true;

  Serial.println("U-Lock Starting...");

  // Initialize Bluetooth
  BLEDevice::init(DEVICE_NAME);

  BLEServer *pServer = BLEDevice::createServer();
  pServer->setCallbacks(new ServerCallbacks());

  // Create BLE service
  BLEService *pService = pServer->createService(SERVICE_UUID);

  // Characteristic for receiving phone commands
  BLECharacteristic *pWriteCharacteristic =
    pService->createCharacteristic(
      WRITE_CHARACTERISTIC_UUID,
      BLECharacteristic::PROPERTY_WRITE
    );

  pWriteCharacteristic->setCallbacks(new CommandCallbacks());

  // Characteristic for sending status to phone
  pNotifyCharacteristic =
    pService->createCharacteristic(
      NOTIFY_CHARACTERISTIC_UUID,
      BLECharacteristic::PROPERTY_NOTIFY |
      BLECharacteristic::PROPERTY_READ
    );

  pNotifyCharacteristic->addDescriptor(new BLE2902());
  pNotifyCharacteristic->setValue("LOCKED");

  // Start BLE service
  pService->start();

  // Start advertising
  BLEAdvertising *pAdvertising = BLEDevice::getAdvertising();
  pAdvertising->addServiceUUID(SERVICE_UUID);
  pAdvertising->start();

  Serial.println("U-Lock BLE Ready!");
  Serial.println("Waiting for phone connection...");
}

void loop() {
  // Waiting for Bluetooth commands.
}
