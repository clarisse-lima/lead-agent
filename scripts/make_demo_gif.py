"""Turn a real lead-agent terminal transcript into an animated terminal GIF.

Lines starting with "You:" are typed out; everything else appears line by line, as the agent prints it.
Text is copied from Clarisse's own terminal; emojis are left out because the terminal font cannot draw them.
"""
import sys
import textwrap
from PIL import Image, ImageDraw, ImageFont

FONT = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf", 17)
BOLD = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf", 17)
COLS, ROWS = 92, 24
CW, LH, PAD, BAR = 10.2, 24, 20, 34
W = int(COLS * CW + 2 * PAD)
H = ROWS * LH + 2 * PAD + BAR
BG, BARBG = (24, 28, 34), (38, 43, 51)
COLORS = {"you": (126, 200, 227), "agent": (230, 234, 238), "dim": (120, 130, 140),
          "tool": (229, 192, 123), "prompt": (152, 195, 121), "text": (210, 214, 220)}


def kind(line, current):
    if line.startswith("You:"):
        return "you"
    if line.startswith("[tokens"):
        return "dim"
    if line.startswith("[tool"):
        return "tool"
    if line.startswith("PS ") or line.startswith("Sorriso Bom agent"):
        return "prompt"
    if line.startswith("Agent:"):
        return "agent"
    return current


def wrap(text, k):
    if not text:
        return [("", k)]
    indent = "      " if k in ("you", "agent") and not text.startswith(("You:", "Agent:")) else ""
    return [(l, k) for l in textwrap.wrap(text, COLS, subsequent_indent=" " * 2 if k in ("tool", "dim") else "",
                                          break_long_words=True)] or [("", k)]


def render(lines, cursor=False):
    im = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(im)
    d.rectangle([0, 0, W, BAR], fill=BARBG)
    for i, c in enumerate([(237, 106, 94), (245, 191, 79), (98, 197, 84)]):
        d.ellipse([16 + i * 22, 11, 28 + i * 22, 23], fill=c)
    d.text((W // 2 - 95, 8), "lead-agent: python agent.py", font=FONT, fill=(150, 158, 168))
    shown = lines[-ROWS:]
    for r, (text, k) in enumerate(shown):
        y = BAR + PAD + r * LH
        x = PAD
        for label in ("You:", "Agent:"):
            if text.startswith(label):
                d.text((x, y), label, font=BOLD, fill=COLORS[k])
                x += CW * (len(label) + 1)
                text = text[len(label) + 1:]
        d.text((x, y), text, font=FONT, fill=COLORS[k])
        if cursor and r == len(shown) - 1:
            cx = x + CW * len(text) + 2
            d.rectangle([cx, y + 3, cx + 9, y + LH - 4], fill=COLORS["you"])
    return im


def build(transcript_path, out_path):
    raw = open(transcript_path, encoding="utf-8").read().split("\n")
    frames, durations, screen, current = [], [], [], "text"

    def snap(ms, cursor=False):
        frames.append(render(screen, cursor).quantize(colors=48, method=Image.Quantize.MEDIANCUT))
        durations.append(ms)

    snap(600)
    for line in raw:
        current = kind(line, current)
        if current == "you" and line.startswith("You:"):
            typed = "You: "
            screen.append((typed, "you"))
            body = line[5:]
            step = max(2, len(body) // 18)
            for i in range(0, len(body), step):
                screen[-1] = (typed + body[: i + step], "you")
                if len(screen[-1][0]) > COLS:  # long input wraps
                    screen.pop()
                    screen.extend(wrap(typed + body[: i + step], "you"))
                snap(55, cursor=True)
            snap(500)
            continue
        for part in wrap(line, current):
            screen.append(part)
        pause = {"dim": 350, "tool": 1100, "prompt": 300}.get(current, 0)
        if current == "agent":
            pause = 900 if line.startswith("Agent:") else 140
        if line == "":
            pause = 60
        snap(pause or 140)
    durations[-1] = 4500
    frames[0].save(out_path, save_all=True, append_images=frames[1:], duration=durations, loop=0,
                   optimize=True, disposal=1)
    print(out_path, len(frames), "frames")


if __name__ == "__main__":
    build(sys.argv[1], sys.argv[2])
