// Guirnalda colgante de luces navideñas (GJS).
//
// Misma geometría, paletas y escenas que src/glacia/engine/lights.py: varios
// tramos en U anclados al borde superior con ganchos, cable grueso de dos
// pasadas y bombillas C9 alargadas con capuchón.

import cairo from 'gi://cairo';

const TAU = Math.PI * 2;

export const PALETTES = {
    classic: [
        [1.00, 0.22, 0.18],
        [0.25, 0.85, 0.35],
        [1.00, 0.78, 0.25],
        [0.35, 0.55, 1.00],
    ],
    aurora: [
        [0.25, 0.85, 1.00],
        [0.55, 0.45, 1.00],
        [0.35, 1.00, 0.85],
        [0.75, 0.55, 1.00],
    ],
    candy: [
        [1.00, 0.45, 0.55],
        [1.00, 1.00, 1.00],
        [1.00, 0.25, 0.30],
        [0.95, 0.65, 0.85],
    ],
    'warm-white': [
        [1.00, 0.85, 0.60],
        [1.00, 0.92, 0.75],
        [1.00, 0.78, 0.50],
    ],
};

const WIRE_DARK = [0.03, 0.04, 0.06];
const WIRE_LIGHT = [0.58, 0.64, 0.75];
const HOOK_COLOR = [0.62, 0.66, 0.74];

export const TOP_INSET = 3;
const BULB_DROP = 1.70;

function mulberry32(seed) {
    let state = seed >>> 0;
    return function random() {
        state = (state + 0x6D2B79F5) | 0;
        let value = Math.imul(state ^ (state >>> 15), 1 | state);
        value = (value + Math.imul(value ^ (value >>> 7), 61 | value)) ^ value;
        return ((value ^ (value >>> 14)) >>> 0) / 4294967296;
    };
}

function quad(p0, control, p1, t) {
    const inv = 1 - t;
    return [
        inv * inv * p0[0] + 2 * inv * t * control[0] + t * t * p1[0],
        inv * inv * p0[1] + 2 * inv * t * control[1] + t * t * p1[1],
    ];
}

function sample(p0, control, p1, samples = 128) {
    const lengths = [];
    const params = [];
    let total = 0;
    let previous = null;
    for (let index = 0; index <= samples; index++) {
        const t = index / samples;
        const point = quad(p0, control, p1, t);
        if (previous !== null)
            total += Math.hypot(point[0] - previous[0], point[1] - previous[1]);
        lengths.push(total);
        params.push(t);
        previous = point;
    }
    return {lengths, params};
}

function parameterAt(lengths, params, distance) {
    let low = 0;
    let high = lengths.length - 1;
    while (low < high) {
        const mid = (low + high) >> 1;
        if (lengths[mid] < distance)
            low = mid + 1;
        else
            high = mid;
    }
    const index = low;
    if (index <= 0)
        return params[0];
    if (index >= lengths.length)
        return params[lengths.length - 1];
    const before = lengths[index - 1];
    const after = lengths[index];
    if (after <= before)
        return params[index];
    const fraction = (distance - before) / (after - before);
    return params[index - 1] + fraction * (params[index] - params[index - 1]);
}

export class Garland {
    constructor({
        width = 1920,
        count = 24,
        sag = 70,
        top = TOP_INSET,
        margin = 20,
        bulbSize = 7,
        palette = 'classic',
        spans = 4,
        seed = 0xC0FFEE,
    } = {}) {
        this.width = width;
        this.count = count;
        this.sag = sag;
        this.top = top;
        this.margin = margin;
        this.bulbSize = bulbSize;
        this.palette = palette in PALETTES ? palette : 'classic';
        this.spans = Math.max(1, Math.trunc(spans));
        this.seed = seed;

        this.hooks = [];
        this.spansList = [];
        this.bulbs = [];
        this.rebuild();
    }

    configure(values) {
        let changed = false;
        for (const [name, raw] of Object.entries(values)) {
            if (!(name in this) && name !== 'spans')
                continue;
            let value = raw;
            if (name === 'count' || name === 'spans')
                value = Math.max(1, Math.trunc(raw));
            else if (['width', 'sag', 'top', 'margin', 'bulbSize'].includes(name))
                value = Number(value);
            else if (name === 'palette' && !(raw in PALETTES))
                value = 'classic';
            if (this[name] === value)
                continue;
            this[name] = value;
            changed = true;
        }
        if (changed)
            this.rebuild();
        return changed;
    }

    rebuild() {
        const width = Math.max(1, this.width);
        const margin = Math.min(Math.max(4, this.margin), Math.max(4, width / 2 - 20));
        const spanCount = Math.max(1, Math.trunc(this.spans));
        const usable = Math.max(1, width - 2 * margin);
        const step = usable / spanCount;

        const random = mulberry32(this.seed);
        const sizes = new Array(spanCount).fill(Math.floor(this.count / spanCount));
        for (let index = 0; index < this.count % spanCount; index++)
            sizes[(index + Math.floor(spanCount / 2)) % spanCount]++;

        const paletteSize = PALETTES[this.palette].length;
        let colorIndex = 0;
        const hooks = [];
        for (let index = 0; index <= spanCount; index++)
            hooks.push(margin + index * step);

        const spans = [];
        const bulbs = [];

        for (let index = 0; index < spanCount; index++) {
            const x0 = hooks[index];
            const x1 = hooks[index + 1];
            const depth = this.sag > 0 ? this.sag * (0.90 + random() * 0.24) : 0;
            const p0 = [x0, this.top];
            const p1 = [x1, this.top];
            const control = [(x0 + x1) / 2, this.top + 2 * depth];
            const {lengths, params} = sample(p0, control, p1);
            const span = {p0, p1, control, depth, bulbs: [], lengths, params};
            const total = lengths[lengths.length - 1] || 1;
            const spanBulbs = Math.max(0, sizes[index]);

            for (let position = 0; position < spanBulbs; position++) {
                const target = total * (position + 0.5) / spanBulbs;
                const t = parameterAt(lengths, params, target);
                const [x, y] = quad(p0, control, p1, t);
                const bulb = {
                    x,
                    y,
                    stem: this.bulbSize * (0.5 + random() * 0.65),
                    radius: this.bulbSize * (0.90 + random() * 0.20),
                    color: colorIndex % paletteSize,
                    phase: random() * TAU,
                    u: (position + 0.5) / spanBulbs,
                };
                colorIndex++;
                span.bulbs.push(bulb);
                bulbs.push(bulb);
            }
            spans.push(span);
        }

        this.hooks = hooks;
        this.spansList = spans;
        this.bulbs = bulbs;
    }

    stripHeight(padding = 18) {
        if (!this.bulbs.length || !this.spansList.length)
            return Math.ceil(this.top + this.sag + padding);
        const deepest = Math.max(...this.spansList.map(span => span.depth));
        const tallest = Math.max(...this.bulbs.map(bulb => bulb.stem + 2.95 * bulb.radius));
        return Math.ceil(this.top + deepest + tallest + 3 * this.bulbSize + padding);
    }
}

export function bulbAlpha(bulb, time, {
    scene = 'twinkle',
    twinkle = 1,
    brightness = 1,
} = {}) {
    const level = Math.min(Math.max(brightness, 0), 1);
    const speed = Math.max(0, twinkle);
    if (speed <= 0.001)
        return level * 0.95;

    const t = time * speed;
    if (scene === 'chase') {
        const wave = 0.5 + 0.5 * Math.sin(TAU * (bulb.u * 2 - 0.35 * t));
        return level * (0.55 + 0.45 * wave ** 2);
    }
    if (scene === 'warm')
        return level * (0.82 + 0.18 * Math.sin(TAU * 0.10 * t + bulb.phase * 0.15));
    return level * (0.70 + 0.30 * Math.sin(TAU * 0.30 * t + bulb.phase));
}

export class BulbSprites {
    constructor(scale = 1) {
        this.scale = Math.max(1, scale);
        this._cache = new Map();
    }

    bulb(colorIndex, radius, paletteName = 'classic') {
        const quantized = Math.round(Math.max(1.5, radius) * 2) / 2;
        const key = `${paletteName}:${colorIndex}:${quantized}`;
        let surface = this._cache.get(key);
        if (surface === undefined) {
            if (this._cache.size >= 96)
                this._cache.delete(this._cache.keys().next().value);
            surface = this._make(colorIndex, quantized, paletteName);
            this._cache.set(key, surface);
        }
        return surface;
    }

    _make(colorIndex, radius, paletteName) {
        const palette = PALETTES[paletteName] ?? PALETTES.classic;
        const [red, green, blue] = palette[colorIndex % palette.length];
        const scale = this.scale;
        const pad = radius * 4.6;
        const side = Math.ceil(pad * 2) + 4;
        const pixels = Math.max(side, Math.ceil(side * scale));
        const surface = new cairo.ImageSurface(cairo.Format.ARGB32, pixels, pixels);
        if (scale !== 1)
            surface.setDeviceScale(scale, scale);

        const cr = new cairo.Context(surface);
        cr.translate(side / 2, side / 2);

        const glow = new cairo.RadialGradient(0, 0, 0, 0, 0, radius * 4.5);
        glow.addColorStopRGBA(0.0, red, green, blue, 0.55);
        glow.addColorStopRGBA(0.22, red, green, blue, 0.30);
        glow.addColorStopRGBA(0.55, red, green, blue, 0.10);
        glow.addColorStopRGBA(1.0, red, green, blue, 0.0);
        cr.setSource(glow);
        cr.arc(0, 0, radius * 4.5, 0, TAU);
        cr.fill();

        const capWidth = radius * 1.05;
        const capHeight = radius * 0.55;
        const capBottom = -radius * 1.15;
        const capTop = capBottom - capHeight;
        roundedRect(cr, -capWidth / 2, capTop, capWidth, capHeight, radius * 0.16);
        const metal = new cairo.LinearGradient(0, capTop, 0, capBottom);
        metal.addColorStopRGBA(0.0, 0.52, 0.55, 0.62, 1.0);
        metal.addColorStopRGBA(0.45, 0.24, 0.26, 0.31, 1.0);
        metal.addColorStopRGBA(1.0, 0.10, 0.11, 0.14, 1.0);
        cr.setSource(metal);
        cr.fill();

        cr.save();
        cr.scale(0.80, 1.25);
        const body = new cairo.RadialGradient(
            -radius * 0.30, -radius * 0.40, radius * 0.05, 0, 0, radius);
        body.addColorStopRGBA(0.0, Math.min(1, red + 0.72), Math.min(1, green + 0.72), Math.min(1, blue + 0.72), 1.0);
        body.addColorStopRGBA(0.30, red, green, blue, 1.0);
        body.addColorStopRGBA(0.78, red * 0.82, green * 0.82, blue * 0.82, 1.0);
        body.addColorStopRGBA(1.0, red * 0.45, green * 0.45, blue * 0.45, 0.98);
        cr.setSource(body);
        cr.arc(0, 0, radius, 0, TAU);
        cr.fill();
        cr.restore();

        cr.save();
        cr.translate(-radius * 0.26, -radius * 0.62);
        cr.rotate(-0.35);
        cr.scale(0.42, 0.95);
        cr.setSourceRGBA(1.0, 1.0, 1.0, 0.78);
        cr.arc(0, 0, radius * 0.30, 0, TAU);
        cr.fill();
        cr.restore();

        surface.flush();
        return surface;
    }
}

function roundedRect(cr, x, y, width, height, radius) {
    radius = Math.min(radius, width / 2, height / 2);
    cr.newSubPath();
    cr.arc(x + width - radius, y + radius, radius, -Math.PI / 2, 0);
    cr.arc(x + width - radius, y + height - radius, radius, 0, Math.PI / 2);
    cr.arc(x + radius, y + height - radius, radius, Math.PI / 2, Math.PI);
    cr.arc(x + radius, y + radius, radius, Math.PI, 1.5 * Math.PI);
    cr.closePath();
}

function strokeSpan(cr, span) {
    const [p0, control, p1] = [span.p0, span.control, span.p1];
    const c1 = [
        p0[0] + (2 / 3) * (control[0] - p0[0]),
        p0[1] + (2 / 3) * (control[1] - p0[1]),
    ];
    const c2 = [
        p1[0] + (2 / 3) * (control[0] - p1[0]),
        p1[1] + (2 / 3) * (control[1] - p1[1]),
    ];

    cr.setLineCap(cairo.LineCap.ROUND);
    cr.setLineWidth(2.8);
    cr.setSourceRGBA(WIRE_DARK[0], WIRE_DARK[1], WIRE_DARK[2], 0.90);
    cr.moveTo(p0[0], p0[1]);
    cr.curveTo(c1[0], c1[1], c2[0], c2[1], p1[0], p1[1]);
    cr.stroke();

    cr.setLineWidth(1.0);
    cr.setSourceRGBA(WIRE_LIGHT[0], WIRE_LIGHT[1], WIRE_LIGHT[2], 0.55);
    cr.moveTo(p0[0], p0[1]);
    cr.curveTo(c1[0], c1[1], c2[0], c2[1], p1[0], p1[1]);
    cr.stroke();
}

function drawHook(cr, x, top) {
    cr.setLineCap(cairo.LineCap.ROUND);
    cr.setLineWidth(2.4);
    cr.setSourceRGBA(HOOK_COLOR[0], HOOK_COLOR[1], HOOK_COLOR[2], 0.95);
    cr.moveTo(x, 0);
    cr.lineTo(x, top + 1.5);
    cr.stroke();

    cr.setLineWidth(1.6);
    cr.arc(x, top + 1, 3, 0, TAU);
    cr.stroke();

    cr.setSourceRGBA(WIRE_LIGHT[0], WIRE_LIGHT[1], WIRE_LIGHT[2], 0.9);
    cr.arc(x, top + 1, 1.4, 0, TAU);
    cr.fill();
}

export function drawLights(cr, garland, sprites, time, {
    scene = 'twinkle',
    brightness = 1,
    twinkle = 1,
} = {}) {
    for (const x of garland.hooks)
        drawHook(cr, x, garland.top);

    for (const span of garland.spansList)
        strokeSpan(cr, span);

    for (const bulb of garland.bulbs) {
        const alpha = bulbAlpha(bulb, time, {scene, twinkle, brightness});
        cr.setLineWidth(1.4);
        cr.setSourceRGBA(WIRE_DARK[0], WIRE_DARK[1], WIRE_DARK[2], 0.85);
        cr.moveTo(bulb.x, bulb.y);
        cr.lineTo(bulb.x, bulb.y + bulb.stem);
        cr.stroke();

        const sprite = sprites.bulb(bulb.color, bulb.radius, garland.palette);
        const [scaleX] = sprite.getDeviceScale();
        const half = sprite.getWidth() / scaleX / 2;
        cr.save();
        cr.translate(bulb.x, bulb.y + bulb.stem + BULB_DROP * bulb.radius);
        cr.setSourceSurface(sprite, -half, -half);
        cr.paintWithAlpha(alpha);
        cr.restore();
    }
}
