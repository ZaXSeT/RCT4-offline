"""Disconnect purchase and ad entry points in the pinned offline base."""
import json
from pathlib import Path
import re


_VIEWS = "assets/Bundle/Tycoon/Views/"
OFFERS = "assets/Bundle/Tycoon/Temporary_InApps.json"
_SALE_ART = {"SaleBadge", "SaleSticker", "SpecialBackground"}
_HIDE = {
    "AmountFieldView.json": {"AddButtonContainer"},
    "MarketplaceMenuView.json": {"ResourcesBtn", "PromotionBtn", "MoreAtariBtn", "SaleBadge"},
    "StatusBarView.json": {"RewardedVideoContainer", "FreeTicketContainer", "TimedPromoContainer",
                           "BigSaverPromoContainer", "StarterPackPromoContainer"},
    "ResourceItemView.json": {"MarketItemButton"},
    "MarketItemOfferView.json": {"MarketItemButton"},
    "TimedPromoInfoView.json": {"GotoMarketplace"},
    "OutOfCoinsView.json": {"CoinsFromOffersButton", "TicketsFromFriendsButton", "TopLeftContainer",
                            "TopRightContainer", "DownLeftContainer", "DownRightOfferwallContainer"},
    "BuildingColorIAPView.json": {"ButtonBuy", "RestorePurchasesLabel", "TestInAppButton"},
    "MusicPlayerSelectionItemView.json": {"PriceButton"},
    "SettingsScreenView.json": {"OriginalMusicContainer"},
    "BuyMusicPackView.json": {"BuyButton", "PriceView"},
    "MenuBarButton.json": {"SaleBadge"},
    "MenuBarButtonCamera.json": {"SaleBadge"},
    "MarketItemView.json": _SALE_ART,
    "MarketItemBusinessView.json": _SALE_ART,
    "MarketItemCoasterView.json": _SALE_ART,
    "MarketItemFoodStandView.json": _SALE_ART,
    "MarketAdView.json": {"MarketAdView"},
    "InfoAdView.json": {"InfoAdView"},
    "GoalAdView.json": {"GoalAdView"},
}


def _center_market(buttons):
    """Center both rows of 114-unit tiles on the 480-unit menu canvas."""
    rows = (("CoastersBtn", "AttractionsBtn", "HotelsBtn"),
            ("BusinessesBtn", "DecorationsBtn", "LimitedAdditionBtn"))
    for top, row in zip((80, 198), rows):
        for left, key in zip((68.5, 183, 297.5), row):
            buttons[key]["Rectangle"] = [left, top, left + 114, top + 114]


def patch_asset(name: str, data: bytes) -> bytes:
    """Keep named nodes for native lookups. Drop events on the hidden subtree."""
    if name == OFFERS:
        if not isinstance(json.loads(data), list):
            raise ValueError("Unexpected offline store catalog")
        return b"[]"
    if not name.startswith(_VIEWS):
        return data
    filename = name.rsplit("/", 1)[-1]
    hidden = _HIDE.get(filename)
    if not hidden:
        return data
    if filename == "MenuBarButtonCamera.json":
        # The pinned camera layout has six stray control bytes after ImageView.
        data = data.replace(b'"ImageView"' + b'\x10' * 6 + b',', b'"ImageView",')
    view = json.loads(data)

    def visit(nodes, blocked=False):
        updated = False
        for key, node in nodes.items():
            if not isinstance(node, dict):
                continue
            if filename == "MarketplaceMenuView.json" and key == "ButtonsContainer":
                _center_market(node["Children"])
                updated = True
            if filename == "AmountFieldView.json" and key == "AmountFieldView":
                # The balance remains visible, including the live digit display.
                node["Touchable"] = False
                updated = True
            if filename == "MarketItemBusinessView.json" and key == "MascotLabel":
                # Generic food stands skip business setup and keep both default
                # descriptions. The game enables this label for actual mascots.
                node["Visible"] = False
                updated = True
            hide = blocked or key in hidden
            if hide:
                node.update(Visible=False, Touchable=False)
                node.pop("Map", None)
                if filename == "AmountFieldView.json":
                    # The button's empty event map allows a runtime handler.
                    # Keep its named views, but move hit areas outside the HUD.
                    if "Rectangle" in node:
                        node["Rectangle"] = [-4096, -4096, -4095, -4095]
                    if node.get("Type") == "ImageView":
                        node.update(Scale=[0, 0], Color=[1, 1, 1, 0])
                elif key in _SALE_ART:
                    # The engine can re-enable sale art when the menu reloads.
                    node.update(Scale=[0, 0], Color=[1, 1, 1, 0])
                updated = True
            updated |= visit(node.get("Children", {}), hide)
        return updated

    if not visit(view):
        return data
    return json.dumps(view, ensure_ascii=False, separators=(",", ":")).encode("utf-8")


_VOID = "    .locals 0\n    return-void"
_FALSE = "    .locals 1\n    const/4 v0, 0x0\n    return v0"
_FAIL = ("    .locals 0\n"
         "    invoke-static {}, Lcom/atari/mobile/rct4m/MyJNIInterface;->onPurchaseFailed()V\n"
         "    return-void")


def _replace(path, actions):
    """Only replace known public methods. Unexpected inputs stop the build."""
    text = path.read_text(encoding="utf-8")
    for name, (body, expected) in actions.items():
        result = "Z" if body == _FALSE else "V"
        signature = re.escape(name) + r"\([^\n)]*\)" + result
        pattern = r"^(\.method public " + signature + r")\n.*?^\.end method$"
        text, count = re.subn(pattern, lambda m: m[1] + "\n" + body + "\n.end method",
                              text, flags=re.MULTILINE | re.DOTALL)
        if count != expected:
            raise ValueError(f"Unexpected {path.name} method {name} ({count} found)")
    if "FreeStore;->" in text:
        raise ValueError("A reference to the old purchase adapter remains")
    path.write_text(text, encoding="utf-8")


def _disabled(*names):
    return {name: (_VOID, 1) for name in names}


def patch_client(folder: Path):
    """Keep the non-null store object expected by JNI. Never start billing."""
    com = folder.parents[2]
    _replace(com / "android/vending/billing/IabHelper.smali", {
        **_disabled("startSetup", "requestItems", "GetPurchasableItems", "consumeItem"),
        "requestPurchase": (_FAIL, 1),
        "launchPurchaseFlow": (_FAIL, 3),
        "launchSubscriptionPurchaseFlow": (_FAIL, 2),
    })
    _replace(com / "amazon/features/AmazonIapHelper.smali", {
        **_disabled("setupIAPOnCreate", "requestItems", "requestPurchasedItems", "onResume"),
        "requestPurchase": (_FAIL, 1),
    })
    _replace(folder / "rct.smali", _disabled("requestFBNativeAd", "requestGoogleNativeAd",
                                            "showStoreDialog"))
    _replace(folder / "NativeAdsContainer.smali", _disabled("showAd"))
    # Offline parks do not use Google Play Games. Its legacy Google+ sign-in
    # starts a background connection that can crash a guest during park entry.
    _replace(folder / "googleplus/rctGooglePlus.smali", _disabled("signIn"))
    _replace(folder / "TapJoyRCT.smali", {
        **_disabled("preloadPlacement", "showPlacement", "sendInAppPurchaseCount"),
        "isPlacementReady": (_FALSE, 1),
        "setupUser": (_FALSE, 1),
    })
    _replace(folder / "supersonic/rctSupersonic.smali", {
        **_disabled("initialize", "showOfferWall", "showRewardedVideo", "getOfferWallCredits",
                    "onPause", "onResume"),
        "isOfferWallAvailable": (_FALSE, 1),
        "isRewardedVideoAvailable": (_FALSE, 1),
    })


def remove_adapter_shop(target: Path):
    """Discard only the five disconnected store classes in the staging directory."""
    for suffix in ("", "$1", "$1$1", "$2", "$3"):
        (target / ("FreeStore" + suffix + ".smali")).unlink()
