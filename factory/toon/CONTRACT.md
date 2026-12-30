# Toon look: animated cartoon scenes that show what the narration says

Drawn entirely in code with skia-python (already a dependency). No downloads, no image models, no new packages.

## Canvas
1080x1920, 30 fps. Floor line y=1250. Important action inside x 80..1000, y 480..1300.
Subtitles occupy roughly y 1290..1540 (dark backing not guaranteed): keep faces and key props above y=1280.
The hook text covers y 300..900 for the first ~2.8 s; a scene-name label sits near y=262.

## Storyboard data (per scene)
    {"set": "lift", "light": "night", "cam": "push", "fx": ["flicker"],
     "actors": [{"id": "meenal", "x": 0.35, "pose": "shock", "face": "scared", "flip": false, "scale": 1.0}],
     "props":  [{"name": "intercom", "x": 0.75, "y": 0.55, "scale": 1.0, "anim": "pulse"}],
     "insert": null}
- x, y are fractions of W, H. Actor x is the centre of the feet line; actors stand on the floor line.
- "insert": a prop name shown as a full-attention close-up (ticket, phone, photo, note...) for the clue moments; actors are then omitted.
- cam: still | push | pull | pan_left | pan_right | shake | close (framed on the speaker) 
- light: day | dusk | night | dark
- anim: none | enter_left | enter_right | rise | drop | shake | pulse | glow | swing | spin | fade_in

## Sets (sets.py)
road, forest, haveli, oldroom, corridor, desk, station, bedroom, kitchen, rooftop, well, lift, shop, hospital,
village_lane, bus_inside, car_inside, highway, office, cctv_room, classroom, riverbank, lobby, stairs, courtyard

## Poses / faces (actors.py)
poses: stand, walk, run, point, hold (holds a phone/paper), sit, lie, shock, peek, crouch, knock, back (seen from behind)
faces: neutral, scared, surprised, happy, angry, sad, serious, sly
looks: man, man_old, woman, woman_old, child, host, shadow (dark silhouette with glowing eyes), ghost (pale, translucent)

## Props (props.py)
bus, car, ambulance, police_jeep, bicycle, phone, ticket, letter, note, photo, key, lock, clock, lantern, torch, candle,
diary, book, bed, door, window, mirror, intercom, bell, parrot, dog, cat, leopard, snake, chai, plate, bag, shoes, saree,
ledger, cctv_screen, atm, receipt, gas_cylinder, rope, bucket, chalk_mark, footprints, handprint, doll, effigy, mannequin,
chair, table, tree, gravestone_free_stone, money, envelope, laptop, fan, switchboard, radio, ball, umbrella

## Python interfaces (do not change signatures)
    sets.draw_back(canvas: skia.Canvas, name: str, light: str, seed: int) -> None   # opaque full frame, static (cached by engine)
    sets.draw_front(canvas, name, light, seed, t: float) -> None                    # optional foreground / moving ambience, may be empty
    actors.draw(canvas, look: str, x: float, y_feet: float, height: float, pose: str, face: str, t: float,
                mouth: float, flip: bool, seed: int) -> None      # x,y in pixels; mouth 0..1 openness; seed = stable per character (hair, clothes)
    props.draw(canvas, name: str, x: float, y: float, size: float, t: float, seed: int) -> None  # (x,y)=centre in pixels, size=width in px
    props.GROUND: set[str]      # props that stand on the floor (engine then treats y as their bottom edge)
    fx.draw(canvas, name: str, t: float, seed: int) -> None         # rain, fog, lightning (single soft flash, never strobe), flicker, dust, fireflies, smoke, speed_lines, heartbeat
    direct.board(script: dict) -> list[dict]     # one storyboard dict per scene: hand-written from content/visuals.json (keyed by story title), else inferred from text
    engine.Toon(cfg, script, spans, env, seed, board).frame(i: int, k: int) -> np.ndarray   # uint8 RGB 1920x1080x3 (rows, cols); env = mouth openness per frame

Unknown names must never raise: fall back to something sensible.
Style: flat vector cartoon with soft gradients, clean dark outlines, strong silhouettes, expressive faces, cinematic night colours.
