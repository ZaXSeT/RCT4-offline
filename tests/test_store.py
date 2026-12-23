import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import store


class StoreTests(unittest.TestCase):
    def test_reactivated_badge_stays_transparent(self):
        data = store.patch_asset(store._VIEWS + "MenuBarButton.json", b'{"SaleBadge":{"Visible":true}}')
        badge = json.loads(data)["SaleBadge"]
        self.assertFalse(badge["Visible"])
        self.assertEqual(badge["Color"][3], 0)
        self.assertEqual(badge["Scale"], [0, 0])

    def test_market_and_dialog_navigation(self):
        buttons = {
            "ResourcesBtn": {"Map": {"openStore": "Click"}, "Children": {
                "Price": {"Touchable": True, "Map": {"purchase": "Click"}}}},
            "AttractionsBtn": {"Touchable": True, "Map": {"build": "Click"}},
            "CloseButton": {"Touchable": True, "Map": {"cancel": "Click"}},
        }
        data = json.dumps({"Menu": {"Children": buttons}}).encode()
        for layout in ("", "fullscreen/", "window/"):
            path = store._VIEWS + layout + "MarketplaceMenuView.json"
            patched = store.patch_asset(path, data)
            result = json.loads(patched)["Menu"]["Children"]
            self.assertEqual(store.patch_asset(path, patched), patched)
            self.assertEqual(result["AttractionsBtn"], buttons["AttractionsBtn"])
            self.assertEqual(result["CloseButton"], buttons["CloseButton"])
            resource = result["ResourcesBtn"]
            for item in (resource, resource["Children"]["Price"]):
                self.assertFalse(item["Visible"])
                self.assertFalse(item["Touchable"])
                self.assertNotIn("Map", item)

    def test_unrelated_assets_are_byte_exact(self):
        for path in ("assets/obb/main.168.obb", "assets/MarketplaceMenuView.json",
                     store._VIEWS + "Other.json"):
            self.assertEqual(store.patch_asset(path, b"\x80\x81"), b"\x80\x81")

    def test_reject_unexpected_billing_methods(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "Example.smali"
            original = ".method public requestPurchase()V\n    .locals 0\n    return-void\n.end method\n"
            path.write_text(original)
            with self.assertRaises(ValueError):
                store._replace(path, {"requestPurchase": (store._FAIL, 2)})
            self.assertEqual(path.read_text(), original)
            store._replace(path, {"requestPurchase": (store._FAIL, 1)})
            self.assertIn("onPurchaseFailed()V", path.read_text())

    def test_remove_only_shop_in_staging(self):
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            for name in ("FreeStore", "FreeStore$1", "FreeStore$1$1", "FreeStore$2",
                         "FreeStore$3", "Store", "State"):
                (folder / (name + ".smali")).touch()
            store.remove_adapter_shop(folder)
            self.assertEqual({f.stem for f in folder.iterdir()}, {"Store", "State"})
