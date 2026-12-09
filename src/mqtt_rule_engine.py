"""ColdGuard MQTT Rule Engine with IF-FOR-THEN false-alarm suppression."""

import argparse
import json
import time
from dataclasses import dataclass
import paho.mqtt.client as mqtt


@dataclass
class Rule:
    name: str
    sensor: str
    operator: str
    threshold: float
    hold_seconds: float
    led_color: str
    breach_start: float | None = None
    active: bool = False

    def evaluate(self, value: float, now: float) -> str | None:
        breached = value > self.threshold if self.operator == "above" else value < self.threshold
        if breached:
            if self.breach_start is None:
                self.breach_start = now
            elif not self.active and (now - self.breach_start) >= self.hold_seconds:
                self.active = True
                return f"[ALERT FIRED] {self.name}: {self.sensor}={value} -> LED {self.led_color}"
        else:
            self.breach_start = None
            if self.active:
                self.active = False
                return f"[CLEARED] {self.name}: {self.sensor}={value} -> LED GREEN"
        return None


RULES = [
    Rule("Warm Excursion", "temperature_c", "above", 8.0, hold_seconds=10, led_color="RED"),
    Rule("Freeze Risk", "temperature_c", "below", 2.0, hold_seconds=10, led_color="BLUE"),
    Rule("Lid Left Open", "light_lux", "above", 50.0, hold_seconds=6, led_color="YELLOW"),
]


def on_message(client, userdata, msg):
    try:
        payload = json.loads(msg.payload.decode("utf-8"))
    except json.JSONDecodeError:
        return
    now = time.time()
    for rule in RULES:
        if rule.sensor in payload:
            status = rule.evaluate(float(payload[rule.sensor]), now)
            if status:
                print(status)


def main():
    parser = argparse.ArgumentParser(description="Run ColdGuard MQTT rule engine.")
    parser.add_argument("--broker", default="192.168.4.1")
    parser.add_argument("--port", type=int, default=1883)
    parser.add_argument("--topic", default="sparrow/+/telemetry")
    args = parser.parse_args()
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
    client.on_message = on_message
    client.connect(args.broker, args.port, keepalive=60)
    client.subscribe(args.topic)
    print(f"Listening on {args.broker}:{args.port} topic '{args.topic}'...")
    client.loop_forever()


if __name__ == "__main__":
    main()
