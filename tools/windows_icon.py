"""Render the original site logo into a Windows icon with an installed browser."""

import struct
from base64 import b64decode
from pathlib import Path

from playwright.sync_api import Error, sync_playwright

from explorer.connectors.session import channels


def icon(source: Path, dest: Path):
    svg = source.read_text(encoding="utf-8")
    sizes = [16, 24, 32, 48, 64, 128, 256]
    with sync_playwright() as driver:
        for channel in channels():
            try:
                browser = driver.chromium.launch(channel=channel, headless=True)
                break
            except Error:
                continue
        else:
            raise SystemExit("请安装 Edge 或 Chrome 后再生成 Windows 图标。")
        page = browser.new_page(offline=True)
        urls = page.evaluate(
            """async ([svg,sizes])=>{
            const image=new Image();
            image.src='data:image/svg+xml;charset=utf-8,'+encodeURIComponent(svg);
            await image.decode();
            return sizes.map(n=>{
                const canvas=document.createElement('canvas');
                canvas.width=canvas.height=n;
                canvas.getContext('2d').drawImage(image,0,0,n,n);
                return canvas.toDataURL('image/png').split(',')[1];
            })
        }""",
            [svg, sizes],
        )
        browser.close()
    header = bytearray(struct.pack("<HHH", 0, 1, len(sizes)))
    images = bytearray()
    for n, data in zip(sizes, urls, strict=True):
        png = b64decode(data)
        header.extend(
            struct.pack(
                "<BBBBHHII",
                n % 256,
                n % 256,
                0,
                0,
                1,
                32,
                len(png),
                6 + 16 * len(sizes) + len(images),
            )
        )
        images.extend(png)
    dest.write_bytes(header + images)


if __name__ == "__main__":
    icon(Path("frontend/public/tide.svg"), Path("tools/tide.ico"))
