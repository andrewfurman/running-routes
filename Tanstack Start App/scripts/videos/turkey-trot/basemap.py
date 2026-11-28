"""Render one large OpenFreeMap basemap (MapLibre in headless Chromium) around a GPS track and save the track's pixel
coordinates on it.  python basemap.py <track.geojson> <finish_idx> <style dark|positron|liberty> <out.png>
Writes <out.png> and <out.json> ({"points": [[x, y], ...]}). © OpenFreeMap © OpenMapTiles © OpenStreetMap contributors."""
import json, sys
from playwright.sync_api import sync_playwright

track, fin, style, out = sys.argv[1], int(float(sys.argv[2])), sys.argv[3], sys.argv[4]
coords = json.load(open(track))["geometry"]["coordinates"][: fin + 1]
SIZE = 3400
html = f"""<!doctype html><html><head><meta charset=utf-8>
<link href="https://unpkg.com/maplibre-gl@4.7.1/dist/maplibre-gl.css" rel="stylesheet">
<script src="https://unpkg.com/maplibre-gl@4.7.1/dist/maplibre-gl.js"></script>
<style>html,body,#m{{margin:0;width:{SIZE}px;height:{SIZE}px}} .maplibregl-ctrl-attrib{{display:none}}</style></head>
<body><div id=m></div><script>
const c={json.dumps(coords)};
const b=c.reduce((a,p)=>[[Math.min(a[0][0],p[0]),Math.min(a[0][1],p[1])],[Math.max(a[1][0],p[0]),Math.max(a[1][1],p[1])]],[[180,90],[-180,-90]]);
window.map=new maplibregl.Map({{container:'m',style:'https://tiles.openfreemap.org/styles/{style}',bounds:b,
  fitBoundsOptions:{{padding:1100}},interactive:false,fadeDuration:0,preserveDrawingBuffer:true,attributionControl:false}});
window.map.on('idle',()=>{{window.done=true}});
</script></body></html>"""
with sync_playwright() as p:
    br = p.chromium.launch(args=["--use-gl=swiftshader", "--enable-webgl", "--ignore-gpu-blocklist"])
    pg = br.new_page(viewport={"width": SIZE, "height": SIZE})
    pg.set_content(html)
    pg.wait_for_function("window.done===true", timeout=180000)
    pg.wait_for_timeout(1500)
    pts = pg.evaluate("c.map(p=>{const q=map.project(p);return [q.x,q.y]})")
    z = pg.evaluate("map.getZoom()")
    pg.screenshot(path=out)
    br.close()
json.dump({"points": pts, "zoom": z, "style": style}, open(out.replace(".png", ".json"), "w"))
print(out, "zoom", round(z, 2), len(pts), "points")
