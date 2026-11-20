"""
Initialization and System Sanity Tests
Validates directory structure, configuration files, and Django health check.
"""

import os
import sys
import unittest
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
BACKEND_DIR = ROOT_DIR / "backend"

# Add backend to sys.path
sys.path.insert(0, str(BACKEND_DIR))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")

import django
django.setup()

from django.test import Client
from django.core.management import call_command


class InitializationSanityTest(unittest.TestCase):
    def test_required_root_directories_exist(self):
        """Verify all mandatory project directories exist."""
        required_dirs = [
            ROOT_DIR / "backend",
            ROOT_DIR / "frontend",
            ROOT_DIR / "ml",
            ROOT_DIR / "federated",
            ROOT_DIR / "docs",
            ROOT_DIR / "scripts",
            ROOT_DIR / "tests",
        ]
        for d in required_dirs:
            self.assertTrue(d.exists() and d.is_dir(), f"Missing directory: {d}")

    def test_required_root_files_exist(self):
        """Verify all mandatory root files exist."""
        required_files = [
            ROOT_DIR / ".gitignore",
            ROOT_DIR / "README.md",
            ROOT_DIR / ".env.example",
        ]
        for f in required_files:
            self.assertTrue(f.exists() and f.is_file(), f"Missing file: {f}")

    def test_backend_apps_exist(self):
        """Verify all backend domain modules are properly configured."""
        required_apps = [
            "config", "users", "hospitals", "donors", "donations",
            "inventory", "blood_requests", "blood_transfers", "notifications", "analytics"
        ]
        for app in required_apps:
            app_path = BACKEND_DIR / app
            self.assertTrue(app_path.exists() and app_path.is_dir(), f"Missing backend app: {app}")

    def test_ml_subdirectories_exist(self):
        """Verify all ML subdirectories exist."""
        required_subdirs = ["data", "preprocessing", "models", "training", "evaluation", "explainability"]
        for sub in required_subdirs:
            p = ROOT_DIR / "ml" / sub
            self.assertTrue(p.exists() and p.is_dir(), f"Missing ML subdirectory: {sub}")

    def test_federated_subdirectories_exist(self):
        """Verify all federated learning subdirectories exist."""
        required_subdirs = ["server", "clients", "strategy", "simulation"]
        for sub in required_subdirs:
            p = ROOT_DIR / "federated" / sub
            self.assertTrue(p.exists() and p.is_dir(), f"Missing federated subdirectory: {sub}")

    def test_django_system_check(self):
        """Verify that Django system check reports zero issues."""
        try:
            call_command("check")
        except Exception as e:
            self.fail(f"Django system check failed: {e}")

    def test_api_health_endpoint(self):
        """Verify that the health check endpoint returns 200 with online status."""
        client = Client()
        response = client.get("/api/v1/health/")
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data.get("status"), "online")
        self.assertIn("Federated Smart Blood Bank", data.get("service", ""))


if __name__ == "__main__":
    unittest.main()
