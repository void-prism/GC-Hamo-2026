import time
import struct
import subprocess  # For system commands
import RPi.GPIO as GPIO
from pyrf24 import RF24, RF24_PA_LOW

# --- PERFORMANCE TUNING ---
MAX_SPEED = 100
MIN_ACTIVATE = 50
SNAP_THRESHOLD = 200
SENSITIVITY = 1.2

# --- MOTOR PINS (BCM) ---
L_PWM, L_DIR = 12, 13
R_PWM, R_DIR = 18, 19
CAMERA_OUT = 23

# GPIO SETUP
GPIO.setmode(GPIO.BCM)
GPIO.setwarnings(False)

for pin in [L_PWM, L_DIR, R_PWM, R_DIR, CAMERA_OUT]:
    GPIO.setup(pin, GPIO.OUT)

left_pwm = GPIO.PWM(L_PWM, 1000)
right_pwm = GPIO.PWM(R_PWM, 1000)
left_pwm.start(0)
right_pwm.start(0)

# RADIO SETUP
radio = RF24(17, 0)
if not radio.begin():
    raise RuntimeError("Radio hardware not responding!")

address = b"1Node"
radio.openReadingPipe(1, address)
radio.setPALevel(RF24_PA_LOW)
radio.startListening()

fmt = "<hhBBB"
payload_size = struct.calcsize(fmt)

# --- TRACKING STATES ---
camera_active = False
camera_btn_prev = 1  # 1 is released (INPUT_PULLUP)
camera_process = None # Placeholder for the running process
last_recv_time = time.time()

def stop_all_motors():
    left_pwm.ChangeDutyCycle(0)
    right_pwm.ChangeDutyCycle(0)
    GPIO.output(L_DIR, GPIO.LOW)
    GPIO.output(R_DIR, GPIO.LOW)

def set_motor(pwm_ctrl, dir_pin, speed):
    speed = max(min(speed, 100), -100)
    if abs(speed) < 0.1:
        pwm_ctrl.ChangeDutyCycle(0)
        GPIO.output(dir_pin, GPIO.LOW)
    elif speed > 0:
        GPIO.output(dir_pin, GPIO.HIGH)
        pwm_ctrl.ChangeDutyCycle(100 - abs(speed))
    else:
        GPIO.output(dir_pin, GPIO.LOW)
        pwm_ctrl.ChangeDutyCycle(abs(speed))
    return speed

print("Receiver Online. Failsafe Active.")

try:
    while True:
        # --- FAILSAFE: Stop motors if signal lost for > 0.5s ---
        if time.time() - last_recv_time > 0.5:
            stop_all_motors()

        if radio.available():
            received = radio.read(payload_size)
            if len(received) != payload_size:
                continue
            
            last_recv_time = time.time()
            x, y, sw, stopBtn, cameraBtn = struct.unpack(fmt, received)

            # --- HARD SHUTDOWN ---
            if stopBtn == 0:
                print("STOP DETECTED: Shutting down system now...")
                stop_all_motors()
                GPIO.cleanup()
                subprocess.run(["sudo", "shutdown", "now"])
                break

            # --- CAMERA TOGGLE LOGIC ---
            # Detect falling edge (Press)
            if cameraBtn == 0 and camera_btn_prev == 1:
                camera_active = not camera_active
                
                if camera_active:
                    print("CAMERA: ON")
                    GPIO.output(CAMERA_OUT, GPIO.HIGH)
                    camera_process = subprocess.Popen(["rpicam-vid -t 0 --inline --width 640 --height 480 --framerate 15 --codec libav --libav-format mpegts -o \"udp://192.168.137.161:8000\"
"])
                else:
                    print("CAMERA: OFF")
                    GPIO.output(CAMERA_OUT, GPIO.LOW)
                    if camera_process:
                         camera_process.terminate()
                         camera_process = None

            camera_btn_prev = cameraBtn

            # --- JOYSTICK CONTROL ---
            offset_x, offset_y = x - 512, y - 512
            l_speed = r_speed = 0

            if abs(offset_y) > MIN_ACTIVATE and abs(offset_x) < SNAP_THRESHOLD:
                raw_ratio = offset_y / 512.0
                speed = (abs(raw_ratio) ** (1 / SENSITIVITY)) * MAX_SPEED
                l_speed = r_speed = speed if raw_ratio > 0 else -speed
            elif abs(offset_x) > MIN_ACTIVATE and abs(offset_y) < SNAP_THRESHOLD:
                raw_ratio = offset_x / 512.0
                speed = (abs(raw_ratio) ** (1 / SENSITIVITY)) * MAX_SPEED
                l_speed, r_speed = (-speed, speed) if raw_ratio > 0 else (speed, -speed)

            final_l = set_motor(left_pwm, L_DIR, l_speed)
            final_r = set_motor(right_pwm, R_DIR, r_speed)

            print(f"L:{final_l:6.1f}% R:{final_r:6.1f}% | CAM:{'ON' if camera_active else 'OFF'}   ", end="\r")

        else:
            time.sleep(0.01)

except KeyboardInterrupt:
    print("\nExiting script.")

finally:
    stop_all_motors()
    if camera_process:
        camera_process.terminate()
    GPIO.cleanup()