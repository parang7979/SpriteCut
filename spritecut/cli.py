import argparse
from importlib import import_module
import sys


COMMANDS = {
    "viewer": ".review.viewer",
    "attack-review": ".review.attacks",
    "pixelate": ".prepare.pixelate",
    "maps": ".render.maps",
    "terrain": ".render.terrain",
    "bake": ".render.bake",
    "fx": ".render.fx",
    "cel-fx": ".render.cel_fx",
    "views": ".prepare.views",
    "parts": ".prepare.parts",
    "parts-exposure": ".review.occlusion",
    "parts-repair": ".prepare.repairs",
    "rig": ".animation.rig",
    "animate": ".animation.character",
    "transition": ".animation.transition",
    "retarget": ".animation.retarget",
    "motion-start": ".animation.motion_start",
    "preview": ".review.playback",
    "jump-review": ".review.jumps",
    "reaction-review": ".review.reactions",
    "foot-review": ".review.foot_contacts",
    "gait-review": ".review.gait",
    "arcs": ".review.joint_arcs",
}


def main():
    parser = argparse.ArgumentParser(prog="spritecut", description="Pixel cutout sprite authoring")
    parser.add_argument("command", choices=COMMANDS)
    args = parser.parse_args(sys.argv[1:2])
    module = import_module(COMMANDS[args.command], __package__)
    module.main(sys.argv[2:])
