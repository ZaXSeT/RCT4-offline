import unittest

import world_labels


class WorldLabelTests(unittest.TestCase):
    method = ".method static translationsJson()Ljava/lang/String;\n"
    finish = "    invoke-virtual {v1}, Lorg/json/JSONObject;->toString()Ljava/lang/String;\n"
    sample = (method + '    const-string v2, "WORLD_MAP_SLOT_VALUE_LABEL"\n'
              '    const-string v3, "WORLD_MAP_SLOT_VISITORS_LABEL"\n'
              + finish + "    move-result-object v1\n    return-object v1\n.end method\n")

    def test_only_fresh_translation_object_uses_hook(self):
        other = self.sample.replace("translationsJson", "anotherMethod")
        hook = "    invoke-static {v1}, Lcom/atari/mobile/rct4m/ParkLabels;->apply(Lorg/json/JSONObject;)Z\n"
        result = world_labels.patch(other + self.sample + other)
        self.assertEqual(result, other + self.sample.replace(self.finish, hook + self.finish) + other)

    def test_fail_closed_on_changed_builder(self):
        for bad in ("", self.sample * 2, world_labels.patch(self.sample),
                    self.sample.replace("VALUE", "OTHER"), self.sample.replace("VISITORS", "OTHER"),
                    self.sample.replace(self.finish, self.finish * 2),
                    self.sample.replace(self.finish, self.finish.replace("v1", "v0")),
                    self.sample.replace(".end method", "")):
            with self.subTest(sample=bad), self.assertRaises(ValueError):
                world_labels.patch(bad)
