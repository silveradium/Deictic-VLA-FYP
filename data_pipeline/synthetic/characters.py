"""NVIDIA digital humans (Isaac 5.1 People/DH_Characters) used as the pointing person. No Isaac imports."""

DH_DIR = "/Isaac/People/DH_Characters"   # relative to the Isaac assets root
# id: (gender, age, ethnicity, stature m, outfit). From the asset server's <id>/<id>.json. The outfits are
# mostly workwear; helmets, safety glasses, masks, ear muffs and hi-vis vests are hidden (hide_gear), which
# leaves T-shirt / shirt / cardigan + trousers / jeans: people at home.
CHARACTERS = {
    "02c80685-06e3-11ef-ae8a-f4b30194174e": ("male", 20, "southeast_asian", 1.760, "unisex_workwear_0001"),
    "1344c2cb-06f9-11ef-8960-f4b30194174e": ("male", 26, "caucasoid", 1.826, "unisex_workwear_0005"),
    "3809dbd8-06f1-11ef-b76b-f4b30194174e": ("female", 41, "northeast_asian", 1.672, "female_casual_0003"),
    "3ca0be41-0420-11ef-933e-b40ede968205": ("male", 57, "caucasoid", 1.796, "unisex_workwear_0001"),
    "6421103e-06b2-11ef-b156-b04f13dd02fd": ("male", 63, "northeast_asian", 1.908, "unisex_workwear_0007"),
    "68334871-06f4-11ef-bf88-f4b30194174e": ("female", 53, "african", 1.603, "unisex_workwear_0006"),
    "6c3a2862-07bd-11ef-8ce1-f4b30194174e": ("male", 43, "african", 1.845, "unisex_workwear_0010"),
    "70adb872-0410-11ef-92d5-b40ede968205": ("male", 57, "african", 1.822, "unisex_workwear_0009"),
    "79dc5092-066b-11ef-86db-f4b30194174e": ("female", 42, "caucasoid", 1.586, "unisex_workwear_0005"),
    "83673a2c-069c-11ef-b339-b04f13dd02fd": ("male", 47, "american", 1.649, "unisex_workwear_0008"),
    "859b675a-06da-11ef-8e40-f4b30194174e": ("male", 63, "caucasoid", 1.808, "unisex_workwear_0007"),
    "8b14c500-07c4-11ef-94b9-f4b30194174e": ("male", 49, "northeast_asian", 1.776, "unisex_workwear_0009"),
    "a03a408f-06dd-11ef-8e87-f4b30194174e": ("male", 58, "caucasoid", 1.707, "unisex_workwear_0001"),
    "a34770f4-06fd-11ef-bbfd-f4b30194174e": ("male", 59, "caucasoid", 1.764, "unisex_workwear_0003"),
    "a3a38303-06b5-11ef-b85f-b04f13dd02fd": ("male", 56, "african", 1.833, "unisex_workwear_0006"),
    "a8777216-069a-11ef-ab41-b04f13dd02fd": ("female", 62, "northeast_asian", 1.581, "female_casual_0003"),
    "c25aaa7e-03f2-11ef-9606-b40ede968205": ("male", 35, "southeast_asian", 1.837, "unisex_workwear_0004"),
    "c638e5d6-0697-11ef-b025-b04f13dd02fd": ("male", 50, "caucasoid", 1.868, "female_casual_0002"),
    "ce9ae2ef-06ed-11ef-8c2e-f4b30194174e": ("female", 24, "caucasoid", 1.656, "unisex_workwear_0004"),
    "d63572fc-0690-11ef-ad97-b04f13dd02fd": ("male", 41, "american", 1.854, "unisex_casual_0003"),
    "f50e69fb-067b-11ef-871f-b04f13dd02fd": ("male", 64, "southeast_asian", 1.793, "unisex_casual_0001"),
}
