"""Locust load test of the Student Notes application (normal workload).

Each simulated student opens the home page most of the time, sometimes
checks the status page and sometimes writes a note. Run from the EC2
instance, for example (web UI on port 8089):

  docker run --rm --network host -v "$PWD":/mnt/locust locustio/locust \
      -f /mnt/locust/locustfile.py --host http://192.168.49.2:30500
"""
import random
import uuid

from locust import HttpUser, between, task


class StudentUser(HttpUser):
    wait_time = between(0.5, 2)
    user_id = None

    def on_start(self):
        """Every simulated student first registers a user account."""
        name = "Load " + uuid.uuid4().hex[:8]
        self.client.post("/users/add", data={
            "name": name, "email": name.lower().replace(" ", ".") + "@load.test"},
            name="/users/add")
        users = self.client.get("/api/users", name="/api/users").json()
        if isinstance(users, list) and users:
            mine = [u for u in users if u["name"] == name]
            self.user_id = (mine or users)[-1]["id"]

    @task(6)
    def view_home_page(self):
        self.client.get("/", name="/ (home page)")

    @task(1)
    def view_status_page(self):
        self.client.get("/status", name="/status")

    @task(1)
    def write_note(self):
        if self.user_id is None:
            return
        self.client.post("/notes/add", data={
            "user_id": self.user_id,
            "title": "Load note " + str(random.randint(1, 100000)),
            "body": "Created by Locust to generate workload."}, name="/notes/add")
