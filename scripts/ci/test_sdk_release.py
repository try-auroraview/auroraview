"""Offline checks for the external SDK release identity gate."""

import base64
import importlib.util
import json
import unittest
from pathlib import Path

SPEC = importlib.util.spec_from_file_location(
    "sdk_release", Path(__file__).with_name("verify_sdk_release.py")
)
release = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(release)


class SdkReleaseTests(unittest.TestCase):
    def package(self, **changes):
        metadata = {
            "name": release.PACKAGE,
            "version": "1.2.3",
            "repository": {"url": release.REPOSITORY},
        }
        metadata.update(changes)
        return metadata

    def test_independent_sdk_release_is_accepted(self):
        release.validate(self.package(), "1.2.3")

    def test_wrong_package_or_release_is_rejected(self):
        for metadata in (self.package(name="another-package"), self.package(version="1.2.4")):
            with self.subTest(metadata=metadata), self.assertRaises(ValueError):
                release.validate(metadata, "1.2.3")

    def test_legacy_core_publisher_and_missing_identity_are_rejected(self):
        for repository in (
            {"url": "git+https://github.com/try-auroraview/auroraview.git"},
            {},
            "https://github.com/try-auroraview/auroraview-web-sdk",
        ):
            with self.subTest(repository=repository), self.assertRaises(ValueError):
                release.validate(self.package(repository=repository), "1.2.3")

    def audit(self, repository):
        statement = {
            "predicate": {
                "buildDefinition": {
                    "externalParameters": {
                        "workflow": {
                            "repository": repository,
                            "path": ".github/workflows/release.yml",
                        }
                    }
                }
            }
        }
        return {
            "verified": [
                {
                    "name": release.PACKAGE,
                    "version": "1.2.3",
                    "attestationBundles": [
                        {
                            "predicateType": release.PROVENANCE,
                            "bundle": {
                                "dsseEnvelope": {
                                    "payload": base64.b64encode(
                                        json.dumps(statement).encode()
                                    ).decode()
                                }
                            },
                        }
                    ],
                }
            ]
        }

    def test_verified_provenance_from_sdk_workflow_is_accepted(self):
        release.validate_audit(
            self.audit("https://github.com/try-auroraview/auroraview-web-sdk"), "1.2.3"
        )

    def test_missing_or_other_repository_provenance_fails(self):
        for report in ({}, self.audit("https://github.com/try-auroraview/auroraview")):
            with self.subTest(report=report), self.assertRaises(ValueError):
                release.validate_audit(report, "1.2.3")

    def test_invalid_signatures_fail_even_with_expected_provenance(self):
        report = self.audit("https://github.com/try-auroraview/auroraview-web-sdk")
        report["invalid"] = [{"name": release.PACKAGE}]
        with self.assertRaises(ValueError):
            release.validate_audit(report, "1.2.3")


if __name__ == "__main__":
    unittest.main()
