#include <SPI.h>
#include <RF24.h>

// --- PIN CONFIGURATION ---
const int X_PIN = A0;       // Joystick X axis
const int Y_PIN = A1;       // Joystick Y axis
const int STOP_PIN = 2;     // Stop button (using internal pull-up)
const int CAMERA_PIN = 3;   // Camera button (using internal pull-up)

// NRF24 Pins: CE=9, CSN=10 (Standard for Arduino Uno/Nano)
RF24 radio(9, 10); 
const byte address[6] = "1Node";

// --- DATA STRUCTURE ---
// Must match Python's "<hhBBB" layout perfectly:
// int16 (2 bytes), int16 (2 bytes), uint8 (1 byte), uint8 (1 byte), uint8 (1 byte)
struct __attribute__((__packed__)) Payload {
  int16_t x;
  int16_t y;
  uint8_t sw;
  uint8_t stopBtn;
  uint8_t cameraBtn;
};

Payload packet;

void setup() {
  Serial.begin(115000);

  // Configure hardware inputs with internal pull-up resistors
  // Pressed = 0, Released = 1
  pinMode(STOP_PIN, INPUT_PULLUP);
  pinMode(CAMERA_PIN, INPUT_PULLUP);

  // Initialize Radio
  if (!radio.begin()) {
    Serial.println(F("Radio hardware not responding!"));
    while (1); // Halt if radio fails
  }

  radio.openWritingPipe(address);
  radio.setPALevel(RF24_PA_LOW); // Match the receiver's power level
  radio.stopListening();         // Set as transmitter
  
  Serial.println(F("Arduino Transmitter Online. Sending..."));
}

void loop() {
  // 1. Read Analog Joystick positions (0 to 1023)
  packet.x = analogRead(X_PIN);
  packet.y = analogRead(Y_PIN);

  // 2. Read Digital Buttons (0 = Pressed, 1 = Released)
  packet.stopBtn = digitalRead(STOP_PIN);
  packet.cameraBtn = digitalRead(CAMERA_PIN);
  packet.sw = 1; // Generic filler value for joystick select pin if unused

  // 3. Transmit payload over the air
  bool success = radio.write(&packet, sizeof(packet));

  // Debug monitoring over Serial Window
  if (success) {
    Serial.print("Sent -> X: "); Serial.print(packet.x);
    Serial.print(" Y: "); Serial.print(packet.y);
    Serial.print(" STOP: "); Serial.print(packet.stopBtn);
    Serial.print(" CAM: "); Serial.println(packet.cameraBtn);
  } else {
    Serial.println("Transmission failed!");
  }

  // 50ms delay creates a steady 20Hz update loop matching your Pi receiver
  delay(50);
}