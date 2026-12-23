import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import store


class StoreTests(unittest.TestCase):
    def test_food_stand_uses_only_its_own_description_by_default(self):
        view = {"BusinessDataContainer": {"Children": {
            "MascotLabel": {"Properties": {"Text": "mascot"}},
            "ReadyInLabel": {"Properties": {"Text": "yield"}},
            "ServesLabel": {"Properties": {"Text": "type"}}}}}
        path = store._VIEWS + "MarketItemBusinessView.json"
        result = store.patch_asset(path, json.dumps(view).encode())
        view["BusinessDataContainer"]["Children"]["MascotLabel"]["Visible"] = False
        self.assertEqual(json.loads(result), view)
        self.assertEqual(store.patch_asset(path, result), result)

    def test_music_purchase_removed_but_volume_still_works(self):
        slider = {"Touchable": True, "Map": {"Changed": "UpdateVolume"}}
        pack = {"Children": {"BuyMusicButton": {"Map": {"Tap": "Buy"}}}}
        view = {"MusicContainer": {"Children": {"OriginalMusicContainer": pack,
                                                "MusicProgressView": slider}}}
        data = store.patch_asset(store._VIEWS + "SettingsScreenView.json", json.dumps(view).encode())
        music = json.loads(data)["MusicContainer"]["Children"]
        self.assertEqual(music["MusicProgressView"], slider)
        hidden = music["OriginalMusicContainer"]
        self.assertFalse(hidden["Visible"])
        self.assertFalse(hidden["Children"]["BuyMusicButton"]["Touchable"])
        self.assertNotIn("Map", hidden["Children"]["BuyMusicButton"])

    def test_balance_shortcut_hidden_without_changing_digits_or_icon(self):
        path = store._VIEWS + "AmountFieldView.json"
        display = {
            "FieldBackground": {"Visible": True, "Type": "ImageView"},
            "LabelContainer": {"Children": {"Label": {"Visible": False},
                                            "MechanicalDigitsLabel": {"Depth": 1}}},
            "IconImageContainer": {"Children": {"IconImage": {"Visible": True}}},
        }
        button = {"Touchable": True, "Visible": True, "Map": {},
                  "Rectangle": [1, 0, 24, 20], "Children": {
                      f"Background {i}": {"Type": "ImageView", "Visible": i == 1}
                      for i in range(1, 4)}}
        background = {"Touchable": True, "Rectangle": [0, 0, 25.5, 20],
                      "Children": {"LeftImage": {"Type": "ImageView"}}}
        shortcut = {"Touchable": True, "Rectangle": [0, 0, 25.5, 20],
                    "Children": {"ButtonBackgroundContainer": background, "AddButton": button}}
        children = dict(display, AddButtonContainer=shortcut)
        data = json.dumps({"AmountFieldView": {
            "Touchable": True, "Visible": True, "Children": children}}).encode()
        patched = store.patch_asset(path, data)
        self.assertEqual(store.patch_asset(path, patched), patched)
        field = json.loads(patched)["AmountFieldView"]
        self.assertTrue(field["Visible"])
        self.assertFalse(field["Touchable"])
        hidden = field["Children"].pop("AddButtonContainer")
        self.assertEqual(field["Children"], display)
        for node in (hidden, *hidden["Children"].values()):
            self.assertFalse(node["Visible"])
            self.assertFalse(node["Touchable"])
            self.assertNotIn("Map", node)
            self.assertLess(max(node["Rectangle"]), 0)
        for part in hidden["Children"].values():
            for image in part["Children"].values():
                self.assertFalse(image["Visible"])
                self.assertFalse(image["Touchable"])
                self.assertEqual(image["Scale"], [0, 0])
                self.assertEqual(image["Color"][3], 0)

    def test_reactivated_badge_stays_transparent(self):
        data = store.patch_asset(store._VIEWS + "MenuBarButton.json", b'{"SaleBadge":{"Visible":true}}')
        badge = json.loads(data)["SaleBadge"]
        self.assertFalse(badge["Visible"])
        self.assertEqual(badge["Color"][3], 0)
        self.assertEqual(badge["Scale"], [0, 0])

    def test_camera_badge_with_padded_image_type(self):
        path = store._VIEWS + "MenuBarButtonCamera.json"
        data = b'{"SaleBadge":{"Type":"ImageView"' + b"\x10" * 6 + b',"Visible":true}}'
        patched = store.patch_asset(path, data)
        badge = json.loads(patched)["SaleBadge"]
        self.assertEqual(badge["Type"], "ImageView")
        self.assertFalse(badge["Visible"])
        self.assertEqual(store.patch_asset(path, patched), patched)
        with self.assertRaises(json.JSONDecodeError):
            store.patch_asset(path, data.replace(b"\x10", b"\x11"))

    def test_item_sale_art_preserves_prices_and_navigation(self):
        items = {"SaleBadge": {}, "SaleSticker": {}, "SpecialBackground": {
            "Children": {"LimitedOfferLabel": {"Visible": True}}}, "NewBadge": {},
            "SalePriceLabel": {"Visible": True}, "LockedSalePriceLabel": {"Visible": True},
            "MarketItemButton": {"Touchable": True, "Map": {"build": "Click"}}}
        data = json.dumps({"Item": {"Children": items}}).encode()
        for variant in ("", "Business", "Coaster", "FoodStand"):
            path = store._VIEWS + f"MarketItem{variant}View.json"
            patched = store.patch_asset(path, data)
            result = json.loads(patched)["Item"]["Children"]
            for key in ("SaleBadge", "SaleSticker", "SpecialBackground"):
                self.assertFalse(result[key]["Visible"])
                self.assertEqual(result[key]["Scale"], [0, 0])
            self.assertFalse(result["SpecialBackground"]["Children"]["LimitedOfferLabel"]["Visible"])
            for key in ("NewBadge", "SalePriceLabel", "LockedSalePriceLabel", "MarketItemButton"):
                self.assertEqual(result[key], items[key])

    def test_market_grid_positions_and_tap_actions(self):
        expected = {
            "CoastersBtn": [68.5, 80, 182.5, 194],
            "AttractionsBtn": [183, 80, 297, 194],
            "HotelsBtn": [297.5, 80, 411.5, 194],
            "BusinessesBtn": [68.5, 198, 182.5, 312],
            "DecorationsBtn": [183, 198, 297, 312],
            "LimitedAdditionBtn": [297.5, 198, 411.5, 312],
        }
        buttons = {key: {"Rectangle": [0, 0, 114, 114], "Touchable": True,
                         "Map": {"On" + key: "Click"}} for key in expected}
        buttons.update(ResourcesBtn={"Touchable": True}, PromotionBtn={"Touchable": True})
        data = json.dumps({"ButtonsContainer": {"Children": buttons}}).encode()
        for layout in ("", "fullscreen/", "window/"):
            path = store._VIEWS + layout + "MarketplaceMenuView.json"
            patched = store.patch_asset(path, data)
            self.assertEqual(store.patch_asset(path, patched), patched)
            result = json.loads(patched)["ButtonsContainer"]["Children"]
            for key, rectangle in expected.items():
                self.assertEqual(result[key], dict(buttons[key], Rectangle=rectangle))
            self.assertFalse(result["ResourcesBtn"]["Touchable"])
            self.assertFalse(result["PromotionBtn"]["Touchable"])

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
