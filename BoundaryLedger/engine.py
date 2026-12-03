*** Begin Patch
*** Update File: BoundaryLedger/engine.py
@@
-SENSITIVITY = {"public": 0, "internal": 1, "confidential": 2, "restricted": 3}
+SENSITIVITY = {"public": 0, "internal": 1, "confidential": 2, "restricted": 3, "external": 0}
@@
-    if not isinstance(domains, dict):
+    if not isinstance(domains, dict):
         raise AnalysisError("data_domains must be an object mapping names to sensitivity labels")
@@
-        if level not in SENSITIVITY:
+        if level not in SENSITIVITY:
@@
-def _policy_decision(policy_data: dict[str, Any], proxy: str, standing_names: list[str], signal_names: list[str]) -> dict[str, Any]:
+def _policy_decision(policy_data: dict[str, Any], proxy: str, standing_names: list[str], signal_names: list[str]) -> dict[str, Any]:
@@
-        "proxy": {"name": proxy, "direction": "maximize"},
+        "proxy": {"name": proxy, "direction": policy_data.get("proxy", {}).get("direction", "maximize")},
*** End Patch