"""Gradually increasing workload (step load) for the HPA demonstration.

The number of simulated users rises step by step, stays high, then falls,
so you can watch the HPA add pods and later remove them.

  time (s)   0-60  60-120  120-180  180-300  300-360  360-420
  users        10      30       60      100       30        5
"""
from locust import LoadTestShape

from locustfile import StudentUser  # noqa: F401  (the user behaviour)


class StepLoad(LoadTestShape):
    stages = [
        {"end": 60, "users": 10, "spawn_rate": 5},
        {"end": 120, "users": 30, "spawn_rate": 5},
        {"end": 180, "users": 60, "spawn_rate": 5},
        {"end": 300, "users": 100, "spawn_rate": 10},
        {"end": 360, "users": 30, "spawn_rate": 10},
        {"end": 420, "users": 5, "spawn_rate": 10},
    ]

    def tick(self):
        run_time = self.get_run_time()
        for stage in self.stages:
            if run_time < stage["end"]:
                return stage["users"], stage["spawn_rate"]
        return None  # stop the test
