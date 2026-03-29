import math


BLOCK_MAP = [
    ((234, 236, 237), "minecraft:white_wool"),
    ((241, 118, 20), "minecraft:orange_wool"),
    ((189, 68, 179), "minecraft:magenta_wool"),
    ((58, 175, 217), "minecraft:light_blue_wool"),
    ((248, 198, 39), "minecraft:yellow_wool"),
    ((112, 185, 25), "minecraft:lime_wool"),
    ((237, 141, 172), "minecraft:pink_wool"),
    ((62, 68, 71), "minecraft:gray_wool"),
    ((142, 142, 134), "minecraft:light_gray_wool"),
    ((21, 137, 145), "minecraft:cyan_wool"),
    ((121, 42, 172), "minecraft:purple_wool"),
    ((53, 57, 157), "minecraft:blue_wool"),
    ((114, 71, 40), "minecraft:brown_wool"),
    ((84, 109, 27), "minecraft:green_wool"),
    ((161, 39, 34), "minecraft:red_wool"),
    ((20, 21, 25), "minecraft:black_wool"),
    ((207, 213, 214), "minecraft:white_concrete"),
    ((224, 97, 0), "minecraft:orange_concrete"),
    ((169, 48, 159), "minecraft:magenta_concrete"),
    ((36, 137, 199), "minecraft:light_blue_concrete"),
    ((241, 175, 21), "minecraft:yellow_concrete"),
    ((94, 168, 24), "minecraft:lime_concrete"),
    ((214, 101, 143), "minecraft:pink_concrete"),
    ((54, 57, 61), "minecraft:gray_concrete"),
    ((125, 125, 115), "minecraft:light_gray_concrete"),
    ((21, 119, 136), "minecraft:cyan_concrete"),
    ((100, 31, 156), "minecraft:purple_concrete"),
    ((44, 46, 143), "minecraft:blue_concrete"),
    ((96, 59, 31), "minecraft:brown_concrete"),
    ((73, 91, 36), "minecraft:green_concrete"),
    ((142, 32, 32), "minecraft:red_concrete"),
    ((8, 10, 15), "minecraft:black_concrete"),
    ((209, 178, 161), "minecraft:white_terracotta"),
    ((161, 83, 37), "minecraft:orange_terracotta"),
    ((149, 88, 108), "minecraft:magenta_terracotta"),
    ((113, 108, 137), "minecraft:light_blue_terracotta"),
    ((186, 133, 35), "minecraft:yellow_terracotta"),
    ((103, 117, 53), "minecraft:lime_terracotta"),
    ((160, 77, 78), "minecraft:pink_terracotta"),
    ((57, 42, 35), "minecraft:gray_terracotta"),
    ((135, 107, 98), "minecraft:light_gray_terracotta"),
    ((86, 91, 91), "minecraft:cyan_terracotta"),
    ((118, 70, 86), "minecraft:purple_terracotta"),
    ((74, 59, 91), "minecraft:blue_terracotta"),
    ((77, 51, 35), "minecraft:brown_terracotta"),
    ((76, 83, 42), "minecraft:green_terracotta"),
    ((143, 61, 47), "minecraft:red_terracotta"),
    ((37, 23, 16), "minecraft:black_terracotta"),
    ((162, 130, 79), "minecraft:oak_planks"),
    ((114, 84, 48), "minecraft:spruce_planks"),
    ((195, 179, 123), "minecraft:birch_planks"),
    ((154, 110, 77), "minecraft:jungle_planks"),
    ((168, 90, 50), "minecraft:acacia_planks"),
    ((66, 43, 20), "minecraft:dark_oak_planks"),
    ((125, 125, 125), "minecraft:stone"),
    ((118, 118, 118), "minecraft:cobblestone"),
    ((216, 203, 156), "minecraft:sandstone"),
    ((137, 126, 126), "minecraft:gravel"),
    ((134, 96, 67), "minecraft:dirt"),
    ((106, 127, 53), "minecraft:grass_block"),
    ((20, 21, 25), "minecraft:coal_block"),
    ((220, 220, 220), "minecraft:iron_block"),
    ((249, 236, 78), "minecraft:gold_block"),
    ((96, 219, 213), "minecraft:diamond_block"),
    ((66, 174, 150), "minecraft:emerald_block"),
    ((20, 18, 29), "minecraft:obsidian"),
    ((249, 255, 254), "minecraft:snow_block"),
    ((138, 196, 255), "minecraft:ice"),
    ((111, 54, 52), "minecraft:netherrack"),
    ((84, 64, 51), "minecraft:soul_sand"),
    ((142, 118, 70), "minecraft:glowstone"),
    ((173, 221, 224), "minecraft:sea_lantern"),
]


def get_nearest_block(r, g, b):
    best_block = "minecraft:white_wool"
    best_distance = float("inf")

    for (br, bg, bb), block_name in BLOCK_MAP:
        distance = math.sqrt((r - br) ** 2 + (g - bg) ** 2 + (b - bb) ** 2)
        if distance < best_distance:
            best_distance = distance
            best_block = block_name

    return best_block
