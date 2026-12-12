"""Build registered 512px sprites and a movable fin from the seven original sheets."""

from __future__ import annotations

import json
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
FRAMES = ROOT / "assets" / "frames"
SIZE = 512


def cells(spec):
    sheet = Image.open(ROOT / spec["sheet"]).convert("RGBA")
    dx, dy = sheet.width / spec["cols"], sheet.height / spec["rows"]
    for i in range(spec["frame_count"]):
        y, x = divmod(i, spec["cols"])
        yield sheet.crop(
            (round(x * dx), round(y * dy), round((x + 1) * dx), round((y + 1) * dy))
        )


def matte(img, name):
    # Most sheets have excellent hair alpha. RGB under zero alpha is garbage,
    # not a chroma key. Only two sheets have a painted, nontransparent backdrop.
    a = np.asarray(img.getchannel("A"), dtype=np.float32)
    if name == "idle":
        rgb = np.asarray(img)[:, :, :3]
        # White paper also shows through the curl, hair and between the shoes.
        # Flooding from the perimeter alone leaves these gaps filled in.
        light = rgb.min(axis=2)
        bg = ((light > 201) & (np.ptp(rgb, axis=2) < 18)) | (a < 145)
        # White lace touches the white paper. Trace the neutral pose once;
        # only the eye region of the other five cells is used below.
        cap = Image.new("L", img.size)
        ImageDraw.Draw(cap).polygon(
            [
                (211, 64),
                (213, 54),
                (218, 45),
                (222, 43),
                (225, 38),
                (231, 34),
                (234, 35),
                (237, 31),
                (243, 28),
                (247, 29),
                (251, 27),
                (257, 26),
                (262, 28),
                (268, 27),
                (276, 29),
                (277, 32),
                (281, 31),
                (286, 34),
                (288, 37),
                (291, 37),
                (295, 41),
                (295, 45),
                (299, 47),
                (299, 65),
            ],
            fill=255,
        )
        lace = np.asarray(cap) > 0
        bg[lace] = False
        bg[483:] |= light[483:] > 172
        count, labels, stats, _ = cv2.connectedComponentsWithStats(bg.astype("uint8"))
        exterior = np.zeros(count, dtype=bool)
        exterior[
            np.unique(np.r_[labels[0], labels[-1], labels[:, 0], labels[:, -1]])
        ] = True
        exterior[0] = False
        x, y, _, _, area = stats[1:].T
        exterior[1:] |= (area > 24) & (y < 225) & ((x > 350) | (x < 145))
        m = (~exterior[labels.astype(np.intp)]).astype("uint8")
        # Discard the low-contrast page corners, then refine the hair silhouette.
        _, ids, components, _ = cv2.connectedComponentsWithStats(m)
        m = (ids == 1 + np.argmax(components[1:, 4])).astype("uint8")
        edge = cv2.dilate(1 - m, np.ones((3, 3), np.uint8)) > 0
        edge[lace] = False
        a = np.where(edge, np.clip((220.0 - light) * 1.95, 0, 255), 255) * m
        # Suppress the white matte in fine strands on dark desktops.
        rgb = rgb.copy()
        rgb[edge] = np.clip(
            rgb[edge].astype(float) - (255 - a[edge, None]) * 0.55, 0, 255
        )
        img = Image.fromarray(rgb).convert("RGBA")
    elif name == "fall":
        # Reject both the grey paper and the oval shadow painted under the feet.
        a = (a - 139) * 2.45
        a[-44:] = np.minimum(
            a[-44:], (np.asarray(img.getchannel("A"), dtype=float)[-44:] - 212) * 7
        )
    else:
        a = (a - 10) * 1.065
    a = np.clip(a, 0, 255).astype("uint8")
    _, ids, stats, _ = cv2.connectedComponentsWithStats((a > 0).astype("uint8"))
    keep = stats[:, 4] >= 30
    keep[0] = False
    a[~keep[ids.astype(np.intp)]] = 0
    img.putalpha(Image.fromarray(a))
    return img


def mix(first, second, weight):
    mask = Image.fromarray(np.clip(weight * 255, 0, 255).astype("uint8"))
    return Image.composite(second.convert("RGBa"), first.convert("RGBa"), mask).convert(
        "RGBA"
    )


def faces(idle, smile):
    y, x = np.mgrid[:SIZE, :SIZE]
    base = idle[0]
    # The blink sheet moves the whole torso. Register the eyes, not the feet.
    for i, dy in enumerate((0, 0, 2, 0, -1, -2)):
        eyelids = Image.new("RGBA", base.size)
        eyelids.paste(idle[i], (0, dy))
        mask = 2.5 * (
            1 - ((x - 249) / 42) ** 2 - ((y - 75 + 0.23 * (x - 249)) / 17) ** 2
        )
        idle[i] = mix(base, eyelids, mask)
    # The smile sheet is portrait-only. Replace the head down to the collar;
    # keep the original raised hand in front and never cut off the legs.
    for i, portrait in enumerate(smile):
        if i >= 3:
            portrait.paste((0, 0, 0, 0), (0, 0, 512, 2))  # bleed from row one
        head = Image.new("RGBA", base.size)
        head.paste(portrait.resize((310, 310), Image.Resampling.LANCZOS), (99, 0))
        seam = np.minimum((140 - y) / 22, np.maximum((316 - x) / 18, (96 - y) / 14))
        smile[i] = mix(base, head, seam)
    # Separate at the dark line behind the knee. A little hidden overlap at the
    # root prevents a seam when the fin pivots independently of the breathing.
    mask = Image.new("L", base.size)
    ImageDraw.Draw(mask).polygon(
        [
            (394, 318),
            (510, 318),
            (510, 508),
            (330, 508),
            (330, 443),
            (343, 409),
            (343, 388),
            (339, 380),
        ],
        fill=255,
    )
    fin = Image.new("RGBA", base.size)
    fin.paste(base, mask=mask)
    ImageDraw.Draw(fin).ellipse((333, 382, 364, 407), fill=(25, 31, 52, 255))
    for frame in idle + smile:
        frame.paste((0, 0, 0, 0), mask=mask)
    return fin


def register(frame: Image.Image, name: str, index: int):
    # Use the same scale across each take. Horizontal anchors track the body,
    # not the bounding box (its width changes as the tail and arms swing).
    scale, anchor = {
        "idle": (1, 251),
        "smile": (1, 251),
        "angry": (0.98, 251),
        "dragged": (0.98, 251),
        "sleep": (0.84, 239),
        "walk": (1.13, 221),
        "fall": (1.15, 221),
        "fin": (1, 251),
    }[name]
    if name == "walk":
        anchor = [228, 221, 212, 213, 222, 219, 217, 226][index]
    elif name == "dragged":
        anchor = [245, 238, 226, 238, 228, 232][index]
    elif name == "fall" and index == 1:
        # No ground shadow while airborne. The raised sole is right of x=230.
        frame.paste((0, 0, 0, 0), (0, 411, 230, frame.height))
    bounds = frame.getchannel("A").point([0] * 121 + [255] * 135).getbbox()
    if not bounds:
        raise ValueError(f"Empty sprite: {name}/{index}")
    # Keep seated and suspended poses on a fixed baseline within their take.
    bottom = {
        "idle": 504,
        "smile": 504,
        "fin": 504,
        "sleep": 504,
        "angry": 505,
        "dragged": 506,
    }.get(name, bounds[3])
    out = Image.new("RGBA", (SIZE, SIZE))
    if scale != 1:
        frame = frame.resize(
            [round(v * scale) for v in frame.size], Image.Resampling.LANCZOS
        )
    out.paste(frame, (round(SIZE / 2 - anchor * scale), SIZE - round(bottom * scale)))
    # Near-zero Lanczos ripples otherwise become invisible Windows hit targets.
    out.putalpha(out.getchannel("A").point([0] * 8 + list(range(8, 256))))
    return out


def icon(idle):
    badge = Image.new("RGBA", (256, 256), "#a5e5f6")
    badge.alpha_composite(
        idle.crop((154, 11, 360, 217)).resize(badge.size, Image.Resampling.LANCZOS)
    )
    circle = Image.new("L", badge.size)
    ImageDraw.Draw(circle).ellipse((0, 0, 255, 255), fill=255)
    badge.putalpha(circle)
    badge.save(
        ROOT / "assets" / "app.ico",
        sizes=[(i, i) for i in (16, 24, 32, 48, 64, 128, 256)],
    )


def main():
    FRAMES.mkdir(parents=True, exist_ok=True)
    try:
        specs = json.loads(
            (ROOT / "config" / "animations.json").read_text(encoding="utf8")
        )["animations"]
    except (OSError, ValueError, KeyError) as exc:
        raise SystemExit(f"Invalid config/animations.json: {exc}") from exc
    takes = {
        name: [matte(f, name) for f in cells(spec)]
        for name, spec in specs.items()
        if name == spec["prefix"]
    }
    takes["fin"] = [faces(takes["idle"], takes["smile"])]
    manifest = {"animations": {}}
    for name, frames in takes.items():
        info = []
        for i, frame in enumerate(frames):
            out = register(frame, name, i)
            path = FRAMES / f"{name}_{i:02d}.png"
            out.save(path)
            if name == "idle" and i == 0:
                icon(out)
            info.append({"file": path.name, "bounds": out.getbbox()})
        manifest["animations"][name] = {
            "source": specs.get(name, specs["idle"])["sheet"],
            "frames": info,
        }
    manifest["summary"] = {"size": SIZE, "totalFrames": sum(map(len, takes.values()))}
    for root in [ROOT, ROOT / "assets"]:
        (root / "manifest.json").write_text(
            json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf8"
        )
    print(manifest["summary"])


if __name__ == "__main__":
    main()
