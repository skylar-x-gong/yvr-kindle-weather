"""Generate one Kindle weather display. Requires Python 3.10+, Pillow and lxml."""

import hashlib
import io
import os
import re
from pathlib import Path
from functools import lru_cache
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from PIL.PngImagePlugin import PngInfo
from urllib.request import urlopen, Request
from urllib.parse import urljoin, urlencode
from lxml import html
from PIL import Image, ImageDraw, ImageFont, ImageEnhance

INDEX = 'https://weather.gc.ca/analysis/index_e.html'
CLIMATE = 'https://climate.weather.gc.ca/climate_data/'
# Fixed UTC-7 offset with the requested display label.
PT = timezone(timedelta(hours=-7), "PST")
DAYS = ("MON/LUN", "TUE/MAR", "WED/MER", "THU/JEU", "FRI/VEN", "SAT/SAM", "SUN/DIM")
CYCLES = ('00','06','12','18')
CLIMATE_ID = "1108395"
OUTPUT_DIR = Path(__file__).resolve().parent if "__file__" in globals() else Path.cwd()
OUTPUT = OUTPUT_DIR / "kindle_yvr_weather.png"
WIDTH, HEIGHT, SIDEBAR = 1448, 1072, 352

# Approximate YVR position on the full ECCC Northern Hemisphere chart.
REFERENCE_SIZE = (1789, 1530)
YVR_PIXEL = (780, 1027)
CROP_WIDTH = 548
YVR_POSITION = (0.62, 0.50)


def crop_map(im):
    size = (WIDTH - SIDEBAR, HEIGHT)
    w, h = im.size
    sx, sy = w / REFERENCE_SIZE[0], h / REFERENCE_SIZE[1]
    if abs(sx / sy - 1) > 0.005:
        raise ValueError(f"Unexpected chart aspect ratio: {w}x{h}")
    x, y = YVR_PIXEL[0] * sx, YVR_PIXEL[1] * sy
    cw = round(CROP_WIDTH * sx)
    ch = round(cw * size[1] / size[0])
    if not (0 < cw <= w and 0 < ch <= h):
        raise ValueError("Crop exceeds chart bounds")
    left = min(max(0, round(x - cw * YVR_POSITION[0])), w - cw)
    top = min(max(0, round(y - ch * YVR_POSITION[1])), h - ch)
    tile = im.crop((left, top, left + cw, top + ch))
    tile = tile.resize(size, Image.Resampling.LANCZOS)
    px = round((x - left + .5) * size[0] / cw - .5)
    py = round((y - top + .5) * size[1] / ch - .5)
    draw = ImageDraw.Draw(tile)
    for radius, color, thick in [(17,"white",8),(15,0,4)]:
        draw.ellipse((px-radius,py-radius,px+radius,py+radius),outline=color,width=thick)
    draw.text((px+17,py-38),"YVR",font=load_font(20,True),fill=0,
                        stroke_width=3,stroke_fill="white")
    return tile


@lru_cache(maxsize=48)
def load_font(size, bold=False):
    """Prefer installed fonts on Linux, macOS and Windows."""
    font_candidates = [
            (
                    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
                    if bold
                    else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
            ),
            "/System/Library/Fonts/Helvetica.ttc",
            "C:\\Windows\\Fonts\\arialbd.ttf" if bold else "C:\\Windows\\Fonts\\arial.ttf",
    ]
    for path in font_candidates:
        if os.path.exists(path):
            return ImageFont.truetype(path, size)
    return ImageFont.load_default()


def get(url):
    with urlopen(Request(url, headers={'User-Agent':'YVR-Weather-Display/3.0', 'Cache-Control':'no-cache'}), timeout=25) as r:
        return r.read()


def clean(el):
    return ' '.join(el.text_content().split())


def chart_links(raw):
    table, = html.fromstring(raw).xpath('//table[caption[@id="surface"]]')
    headers = table.xpath('.//tr[1]/th')
    col, = [i for i, h in enumerate(headers) if 'Complete' in clean(h)
            and 'Northern Hemispheric coverage' in clean(h)]
    result = {}
    for row in table.xpath('.//tr[td]'):
        for link in row.xpath('./td')[col].xpath('.//a[@href]'):
            if clean(link) in CYCLES:
                result[clean(link)] = urljoin(INDEX, link.get('href'))
    if set(result) != set(CYCLES) or len(set(result.values())) != 4:
        raise ValueError('Expected four distinct Northern Hemisphere charts.')
    return result


# Digit masks for the fixed-width CMC footer. Each byte is an 8-pixel row.
# Align each glyph to its ink bounds before comparing it to the masks.
DIGITS = (
    0x3c3c664242c2c3c3c3c3c3c3c24242663c18,  # 0
    0x181818181818181818181818181818181818,  # 1
    0x3c7e42c3830302061e3c604040c0c0c0ffff,  # 2
    0x3c7e66420202061c1e060303034242667e3c,  # 3
    0x06060e0e1616262646468686ffff06060606,  # 4
    0x7e7e404040587c6642020303034242667e3c,  # 5
    0x3c3e624040c0c0fcfec2c2c3c34342663e1c,  # 6
    0xffff030306060c0c18181830303060606060,  # 7
    0x3c7e66424242663c7e42c2c3c3c3c2667e3c,  # 8
    0x387c66c2c2c3c343437f3f03030202467c38,  # 9
)


def read_digit(strip, center):
    cell = strip.crop((center - 5, 0, center + 5, 18))
    bounds = cell.getbbox()
    if not bounds or bounds[3] - bounds[1] < 15:
        raise ValueError("Incomplete chart timestamp.")
    left, _, right, _ = bounds
    width = right - left
    if width <= 3:
        return "1"
    if width > 9:
        raise ValueError("Unexpected timestamp width.")
    glyph = cell.crop((left, 0, right, 18)).resize((8, 18), Image.Resampling.NEAREST)
    bits = int.from_bytes(glyph.tobytes(), "big")
    scores = sorted(((bits ^ mask).bit_count(), i) for i, mask in enumerate(DIGITS) if i != 1)
    if scores[0][0] > 35 or scores[1][0] - scores[0][0] < 4:
        raise ValueError("Ambiguous timestamp digit.")
    return str(scores[0][1])


def chart_time(image, cycle):
    """Read the printed VHHZ and YYYY/MM/DD before cropping the full chart."""
    w, h = image.size
    if w not in (1789, 1790) or h != 1530:
        raise ValueError(f"Unsupported CMC layout: {w}x{h}")
    dx = w - 1789
    strip = image.crop((dx, h-26, dx+264, h-8)).convert("L")
    strip = strip.point(lambda v: 255 if v < 128 else 0, mode="1")
    digits = "".join(read_digit(strip, x) for x in (28,39,156,167,178,188,210,220,242,252))
    if digits[:2] != cycle:
        raise ValueError(f"Printed hour {digits[:2]}Z differs from column link {cycle}Z.")
    stamp = datetime.strptime(digits, "%H%Y%m%d").replace(tzinfo=timezone.utc)
    if stamp > datetime.now(timezone.utc) or stamp.year < 2020:
        raise ValueError(f"Implausible chart time: {stamp}")
    return stamp


def fetch_chart(item):
    cycle, url = item
    for attempt in range(2):
        try:
            with Image.open(io.BytesIO(get(url))) as im:
                stamp = chart_time(im, cycle)
                return stamp, im.convert("L")
        except (ValueError, OSError) as exc:
            if attempt:
                raise RuntimeError(f"Cannot verify {cycle}Z. Output unchanged: {exc}") from exc
            print(f"Retrying {cycle}Z: {exc}")


def latest_chart():
    links = chart_links(get(INDEX))
    with ThreadPoolExecutor(max_workers=4) as pool:
        charts = sorted(pool.map(fetch_chart, links.items()), key=lambda pair: pair[0])
    for stamp, _ in charts:
        print(f"Verified chart: {stamp:%Y-%m-%d %HZ}")
    stamp, image = charts[-1]
    if OUTPUT.exists():
        with Image.open(OUTPUT) as previous:
            saved = previous.info.get("AnalysisUTC")
        if saved and stamp < datetime.fromisoformat(saved):
            raise RuntimeError("All four charts are older than the saved chart. Output unchanged.")
    return stamp.astimezone(PT), crop_map(image)


def number(s):
    match = re.match(r'^(-?\d+(?:\.\d+)?)',s)
    return float(match[1]) if match else None


def records(raw, hourly):
    doc = html.fromstring(raw.decode('utf-8'))
    if not doc.xpath('//*[@aria-labelledby="climateid" and normalize-space(.)=$id]',id=CLIMATE_ID):
        raise ValueError('Unexpected climate station ID.')
    prefix = 'Hourly Data Report for ' if hourly else 'Daily Data Report for '
    table, = doc.xpath('//table[caption[starts-with(normalize-space(.),$p)]]',p=prefix)
    title = clean(table.find('caption'))[len(prefix):]
    # Parse English month names independently of the system locale.
    month = 'January February March April May June July August September October November December'.split().index(title.split()[0])+1
    base = datetime(int(title.split()[-1]),month,int(title.split()[1].strip(',')) if hourly else 1,tzinfo=PT)
    rows = table.xpath('.//tr')
    names = [clean(c).replace(' ','') for c in rows[0].xpath('./th|./td')]
    keys = (['TIMELST','Temp','DewPoint','RelHum','WindDir','WindSpd','StnPress','Weather']
            if hourly else ['DAY','MaxTemp','MinTemp','TotalPrecip','SpdofMaxGust'])
    cols = [next(i for i,n in enumerate(names) if n.startswith(k)) for k in keys]
    values = {}
    for row in rows[1:]:
        cells = row.xpath('./th|./td')
        if len(cells) <= max(cols):
            continue
        key,*v = [clean(cells[i]) for i in cols]
        if hourly:
            if not re.fullmatch(r'\d{2}:00',key):
                continue
            t = base.replace(hour=int(key[:2]))
            if number(v[0]) is None:
                continue
            values[t] = [number(x) for x in v[:-1]]+[v[-1] if not v[-1].startswith('Legend') else '']
        elif re.fullmatch(r'\d{1,2}',key) and any(number(x) is not None for x in v[:3]):
            values[base.replace(day=int(key))] = v
    return values


def climate(kind, day):
    query = urlencode(dict(climate_id=CLIMATE_ID,Year=day.year,Month=day.month,Day=day.day,time='LST'))
    return records(get(CLIMATE+kind+'_data_e.html?'+query),kind=='hourly')


def weather():
    now = datetime.now(PT)
    obs = {}
    for offset in range(4):
        obs.update(climate('hourly',now-timedelta(days=offset)))
        obs = {k:v for k,v in obs.items() if k<=now}
        if obs and (max(obs).hour>=3 or max(obs)-timedelta(hours=3) in obs):
            break
    if not obs:
        raise ValueError('No hourly readings available in the last four days.')
    t = max(obs)
    temp,dew,rh,direction,speed,pressure,sky = obs[t]
    prev = obs.get(t-timedelta(hours=3),[None]*6)[5]
    # YVR local reports already use UTC-7. Keep their published timestamps.
    days = climate('daily',t)
    if not any(k<=t for k in days):
        days.update(climate('daily',t.replace(day=1)-timedelta(days=1)))
    d = max((k for k in days if k<=t),default=None)
    high,low,total,gust = days.get(d,['']*4)
    wind = '--'
    if speed == 0:
        wind = 'Calm'
    elif speed is not None:
        compass = 'N NNE NE ENE E ESE SE SSE S SSW SW WSW W WNW NW NNW'.split()
        point = compass[int(direction*10/22.5+.5)%16] if direction else '--'
        wind = f'{point}  {speed:g} km/h'
    def fmt(x, spec='.1f'):
        return format(x,spec) if x is not None else '--'
    return [
        ('HOURLY OBS',t.strftime('%b %d %H:%M %Z')),
        ('TEMP',fmt(temp)+'°C'),
        ('DEW POINT',fmt(dew)+'°C'),
        ('RH  /  T − Td',fmt(rh,'g')+'%   /   '+fmt(temp-dew if dew is not None else None)+'°C'),
        ('STATION PRESSURE',fmt(pressure*10 if pressure is not None else None)+' hPa'),
        ('3h change',fmt((pressure-prev)*10 if pressure is not None and prev is not None else None,'+.1f')+' hPa'),
        ('WIND',wind), ('WEATHER',sky or '--'),
        ('DAILY OBS',d.strftime('%b %d, %Y') if d else '--'),
        ('High / Low',fmt(number(high))+'° / '+fmt(number(low))+'°'),
        ('Precip','Trace' if 'LegendT' in total or total=='T' else fmt(number(total))+' mm'),
        ('Max gust',fmt(number(gust),'g')+' km/h')]


def chart_label(stamp):
    utc = stamp.astimezone(timezone.utc)
    return f"V{utc:%H}Z {DAYS[utc.weekday()]} {utc:%Y/%m/%d}"


def render(tile, stamp, data):
    w, h, side = WIDTH, HEIGHT, SIDEBAR
    tile = ImageEnhance.Contrast(tile).enhance(1.45)
    board = Image.new(tile.mode,(w,h),'white')
    board.paste(tile)
    p = ImageDraw.Draw(board)
    x = w-side
    p.line((x,0,x,h),fill='black',width=4)
    def label(s,y,size,bold=False,right=False,invert=False):
        font = load_font(size,bold)
        while font.getlength(s)>side-32 and size>12:
            size -= 1
            font = load_font(size,bold)
        p.text((w-15 if right else x+17,y),s,font=font,
               anchor='rm' if right else 'lm',fill='white' if invert else 'black')
    p.rectangle((x,0,w,108),fill='black')
    label('YVR',32,42,True,invert=True)
    label(chart_label(stamp),79,28,True,invert=True)
    label('VANCOUVER TIME',134,21,True)
    label(stamp.astimezone(PT).strftime('%b %d, %Y  %H:%M %Z'),173,28,True)
    label('OBS ' + data[0][1],227,17,True,right=True)
    for i,y in [(1,227),(2,331),(3,431),(4,524),(6,658),(7,750),(8,844)]:
        key,value = data[i]
        label(key,y,21,True)
        label(value,y+(46 if i in (1,2) else 39),50 if i in (1,2) else (29 if i == 8 else 35),True)
    for i,y in [(5,608),(9,932),(10,982),(11,1032)]:
        a,b = data[i]
        label(a,y,22)
        label(b,y,24,True,True)
    for y in (201,307,410,498,632,724,815,905):
        p.line((x,y,w,y), fill="black", width=2)
    return board.transpose(Image.Transpose.ROTATE_270)


def main():
    print("Checking all four UTC charts...", flush=True)
    stamp, tile = latest_chart()
    utc = stamp.astimezone(timezone.utc)
    previous = None
    if OUTPUT.exists():
        with Image.open(OUTPUT) as prior:
            previous = prior.info.get("AnalysisUTC")
    if previous != utc.isoformat():
        image = render(tile, stamp, weather())
        metadata = PngInfo()
        metadata.add_text("AnalysisUTC", utc.isoformat())
        temporary = OUTPUT.with_suffix(".tmp")
        image.save(temporary, format="PNG", pnginfo=metadata)
        temporary.replace(OUTPUT)
    else:
        print("No new analysis. Keeping the published image.")
    digest = hashlib.sha256(OUTPUT.read_bytes()).hexdigest()
    # Unix time and hash bind this UTC cycle to the matching PNG.
    manifest = f"{int(utc.timestamp())} {digest}\n"
    OUTPUT.with_name("version.txt").write_text(manifest, encoding="ascii")
    print(f"Published pair ready: {utc:%Y-%m-%d %HZ}")


if __name__ == "__main__":
    main()
