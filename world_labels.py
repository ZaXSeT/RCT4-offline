"""Apply the same slot labels to fresh translations and previously saved data."""


def patch(raw):
    """Pass only the final translation object to the local label adapter."""
    method = ".method static translationsJson()Ljava/lang/String;\n"
    finish = "    invoke-virtual {v1}, Lorg/json/JSONObject;->toString()Ljava/lang/String;\n"
    hook = "    invoke-static {v1}, Lcom/atari/mobile/rct4m/ParkLabels;->apply(Lorg/json/JSONObject;)Z\n"
    if raw.count(method) != 1:
        raise ValueError("Unexpected translation builder")
    begin = raw.index(method)
    end = raw.index(".end method", begin)
    body = raw[begin:end]
    if (body.count(finish) != 1 or "ParkLabels;->apply" in body
            or any(body.count(f'"WORLD_MAP_SLOT_{key}_LABEL"') != 1 for key in ("VALUE", "VISITORS"))):
        raise ValueError("Unexpected world map translations")
    pos = raw.index(finish, begin)
    return raw[:pos] + hook + raw[pos:]
