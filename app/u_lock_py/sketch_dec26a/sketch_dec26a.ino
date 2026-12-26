
#include <Arduino.h>
#include <NimBLEDevice.h>
#include "config.h"

#define SERVICE_UUID "12345678-1234-5678-1234-56789abcdef0"
#define CMD_UUID     "12345678-1234-5678-1234-56789abcdef1"
#define STATE_UUID   "12345678-1234-5678-1234-56789abcdef2"
#define BATT_UUID    "c0de0004-7a1b-4c2d-9e3f-0a1b2c3d4e5f"

constexpr uint32_t UNLOCK_PULSE_MS = 5000;

NimBLECharacteristic *stateChar = nullptr;
NimBLECharacteristic *battChar = nullptr;

volatile int pendingCmd = 0;

bool isLocked = true;
bool solenoidActive = false;
uint32_t unlockStartedAt = 0;
bool deviceConnected = false;

void publishState() {
    const char *value = isLocked ? "LOCKED" : "UNLOCKED";

    stateChar->setValue(value);

    if (deviceConnected) {
        stateChar->notify();
    }

    Serial.print("State: ");
    Serial.println(value);
}

void lockDevice() {
    digitalWrite(MOTOR_GATE_PIN, LOW);

    solenoidActive = false;
    isLocked = true;

    publishState();

    Serial.println("Solenoid OFF. Umbrella LOCKED.");
}

void unlockDevice() {
    digitalWrite(MOTOR_GATE_PIN, HIGH);

    solenoidActive = true;
    isLocked = false;
    unlockStartedAt = millis();

    publishState();

    Serial.println("Solenoid ON. Umbrella UNLOCKED for 5 seconds.");
}

class ServerCallbacks : public NimBLEServerCallbacks {
    void onConnect(NimBLEServer *server, NimBLEConnInfo &info) override {
        deviceConnected = true;
        Serial.println("Phone connected.");
    }

    void onDisconnect(NimBLEServer *server, NimBLEConnInfo &info, int reason) override {
        deviceConnected = false;

        Serial.println("Phone disconnected.");

        NimBLEDevice::startAdvertising();
    }
};

class CommandCallbacks : public NimBLECharacteristicCallbacks {
    void onWrite(
        NimBLECharacteristic *characteristic,
        NimBLEConnInfo &info
    ) override {
        NimBLEAttValue value = characteristic->getValue();

        if (value.size() == 0) return;

        String command;

        for (size_t i = 0; i < value.size(); i++) {
            command += (char)value.data()[i];
        }

        command.trim();
        command.toUpperCase();

        Serial.print("Received command: ");
        Serial.println(command);

        if (command == "LOCK") {
            pendingCmd = 1;
        }
        else if (command == "UNLOCK") {
            pendingCmd = 2;
        }
    }
};

void setup() {
    Serial.begin(115200);

    pinMode(MOTOR_GATE_PIN, OUTPUT);

    // Safe startup state: solenoid OFF, umbrella LOCKED.
    digitalWrite(MOTOR_GATE_PIN, LOW);

    solenoidActive = false;
    isLocked = true;

    NimBLEDevice::init("U-Lock");

    NimBLEServer *server = NimBLEDevice::createServer();
    server->setCallbacks(new ServerCallbacks());

    NimBLEService *service = server->createService(SERVICE_UUID);

    NimBLECharacteristic *cmdChar = service->createCharacteristic(
        CMD_UUID,
        NIMBLE_PROPERTY::WRITE | NIMBLE_PROPERTY::WRITE_NR
    );

    cmdChar->setCallbacks(new CommandCallbacks());

    stateChar = service->createCharacteristic(
        STATE_UUID,
        NIMBLE_PROPERTY::READ | NIMBLE_PROPERTY::NOTIFY
    );

    battChar = service->createCharacteristic(
        BATT_UUID,
        NIMBLE_PROPERTY::READ | NIMBLE_PROPERTY::NOTIFY
    );

    stateChar->setValue("LOCKED");
    battChar->setValue("0");

    service->start();

    publishState();

    NimBLEAdvertising *advertising = NimBLEDevice::getAdvertising();

    advertising->addServiceUUID(SERVICE_UUID);
    advertising->enableScanResponse(true);
    advertising->start();

    Serial.println("========================");
    Serial.println("U-Lock BLE Ready");
    Serial.println("Initial state: LOCKED");
    Serial.println("========================");
}

void loop() {
    if (pendingCmd != 0) {
        int command = pendingCmd;
        pendingCmd = 0;

        if (command == 1) {
            Serial.println("BLE Command: LOCK");
            lockDevice();
        }
        else if (command == 2) {
            Serial.println("BLE Command: UNLOCK");
            unlockDevice();
        }
    }

    // Automatically return to LOCKED after 5 seconds.
    if (
        solenoidActive &&
        millis() - unlockStartedAt >= UNLOCK_PULSE_MS
    ) {
        Serial.println("5 seconds completed.");
        lockDevice();
    }

    delay(10);
}
