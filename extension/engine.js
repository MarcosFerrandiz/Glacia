// Motor de partículas para GNOME Shell.
//
// Es el mismo modelo que src/glacia/engine/particles.py, portado a GJS para
// que el overlay de GNOME (que no admite layer-shell) se comporte igual que el
// de KDE/wlroots/X11 sin compartir proceso con la aplicación GTK4.

import cairo from 'gi://cairo';

const TAU = Math.PI * 2;
const MAX_DT = 0.05;

export const SNOW = 'snow';
export const RAIN = 'rain';

const SUPPORTED = new Set([SNOW, RAIN]);

function mulberry32(seed) {
    let state = seed >>> 0;
    return function random() {
        state = (state + 0x6D2B79F5) | 0;
        let value = Math.imul(state ^ (state >>> 15), 1 | state);
        value = (value + Math.imul(value ^ (value >>> 7), 61 | value)) ^ value;
        return ((value ^ (value >>> 14)) >>> 0) / 4294967296;
    };
}

export class ParticleSystem {
    constructor({
        kind = null,
        effect = null,
        width = 1920,
        height = 1080,
        intensity = 160,
        speed = 70,
        wind = 0,
        size = 4,
        accumulate = false,
        seed = 0xC0FFEE,
    } = {}) {
        const requested = kind ?? effect ?? SNOW;
        this.kind = SUPPORTED.has(requested) ? requested : SNOW;
        this.width = Math.max(1, width);
        this.height = Math.max(1, height);
        this.intensity = Math.max(0, Math.trunc(intensity));
        this.speed = speed;
        this.wind = wind;
        this.size = Math.max(0.1, size);
        this.accumulate = accumulate === true;
        this._random = mulberry32(seed);
        this.particles = [];
        this.landings = [];
        this.reset();
    }

    configure(values) {
        let regenerated = false;
        for (const [name, raw] of Object.entries(values)) {
            // 'effect' es la clave GSettings; 'kind' el nombre interno
            const key = name === 'effect' ? 'kind' : name;
            if (key === 'particles' || !(key in this))
                continue;

            let value = raw;
            if (key === 'kind')
                value = SUPPORTED.has(raw) ? raw : SNOW;
            else if (['width', 'height', 'size', 'speed', 'wind'].includes(key))
                value = Number(value);
            else if (key === 'accumulate')
                value = raw === true;
            else if (key === 'intensity')
                value = Math.max(0, Math.trunc(raw));

            if (this[key] === value)
                continue;
            this[key] = value;
            if (['kind', 'intensity', 'width', 'height'].includes(key))
                regenerated = true;
        }
        if (regenerated)
            this.reset();
        return regenerated;
    }

    resize(width, height) {
        width = Math.max(1, width);
        height = Math.max(1, height);
        if (width === this.width && height === this.height)
            return;
        this.width = width;
        this.height = height;
        this.reset();
    }

    reset() {
        this.landings = [];
        this.particles = [];
        for (let index = 0; index < this.intensity; index++)
            this.particles.push(this._spawn(this._random() * this.height * 2 - this.height));
    }

    _spawn(y = null) {
        const random = this._random;
        const width = this.width;
        if (y === null)
            y = -random() * this.height;

        if (this.kind === RAIN) {
            return {
                x: (random() * 1.2 - 0.1) * width,
                y,
                size: this.size * (0.7 + random() * 0.5),
                alpha: 0.15 + random() * 0.3,
                phase: 0,
                spin: 0,
                kind: RAIN,
            };
        }

        return {
            x: (random() * 1.1 - 0.05) * width,
            y,
            size: this.size * (0.45 + random() * 0.95),
            alpha: 0.35 + random() * 0.6,
            phase: random() * TAU,
            spin: -0.8 + random() * 1.6,
            kind: SNOW,
        };
    }

    takeLandings() {
        const landings = this.landings;
        this.landings = [];
        return landings;
    }

    step(dt) {
        dt = Math.min(Math.max(Number(dt), 0), MAX_DT);
        if (dt === 0)
            return;

        const height = this.height;
        const width = this.width;
        const sizeRef = Math.max(this.size, 1e-6);

        for (let index = 0; index < this.particles.length; index++) {
            const particle = this.particles[index];
            if (particle.kind === SNOW) {
                particle.phase += particle.spin * dt;
                particle.x += (this.wind + Math.sin(particle.phase) * this.speed * 0.45) * dt;
                particle.y += this.speed * (0.55 + 0.5 * particle.size / sizeRef) * dt;
            } else {
                particle.x += this.wind * 1.5 * dt;
                particle.y += this.speed * 7.0 * dt;
            }

            if (particle.y - particle.size > height ||
                particle.x < -4 * particle.size ||
                particle.x > width + 4 * particle.size) {
                if (this.accumulate && particle.kind === SNOW &&
                    particle.y - particle.size > height &&
                    particle.x >= 0 && particle.x <= width)
                    this.landings.push([particle.x, particle.size]);
                this.particles[index] = this._spawn();
            }
        }
    }
}

class SpriteCache {
    constructor(scale = 1) {
        this._cache = new Map();
        this._scale = Math.max(1, scale);
    }

    flake(radius) {
        const quantized = Math.round(Math.max(1.5, radius) * 2) / 2;
        let surface = this._cache.get(quantized);
        if (surface === undefined) {
            surface = this._makeFlake(quantized);
            if (this._cache.size > 96)
                this._cache.delete(this._cache.keys().next().value);
            this._cache.set(quantized, surface);
        }
        return surface;
    }

    _makeFlake(radius) {
        const scale = this._scale;
        const side = Math.ceil(radius * 3.2) + 2;
        const pixels = Math.ceil(side * scale);
        const surface = new cairo.ImageSurface(cairo.Format.ARGB32, pixels, pixels);
        if (scale !== 1)
            surface.setDeviceScale(scale, scale);
        const cr = new cairo.Context(surface);
        const center = side / 2;
        cr.translate(center, center);

        const glow = new cairo.RadialGradient(0, 0, 0, 0, 0, radius * 1.55);
        glow.addColorStopRGBA(0.0, 1, 1, 1, 0.55);
        glow.addColorStopRGBA(0.55, 1, 1, 1, 0.18);
        glow.addColorStopRGBA(1.0, 1, 1, 1, 0.0);
        cr.setSource(glow);
        cr.arc(0, 0, radius * 1.55, 0, TAU);
        cr.fill();

        cr.setLineCap(cairo.LineCap.ROUND);
        cr.setLineWidth(Math.max(0.9, radius * 0.26));
        cr.setSourceRGBA(1, 1, 1, 0.95);
        for (let arm = 0; arm < 6; arm++) {
            const angle = arm * TAU / 6;
            const cosA = Math.cos(angle);
            const sinA = Math.sin(angle);
            cr.moveTo(0, 0);
            cr.lineTo(cosA * radius, sinA * radius);
            for (const barb of [-0.62, 0.62]) {
                cr.moveTo(cosA * radius * 0.6, sinA * radius * 0.6);
                cr.lineTo(
                    cosA * radius * 0.6 + Math.cos(angle + barb) * radius * 0.38,
                    sinA * radius * 0.6 + Math.sin(angle + barb) * radius * 0.38);
            }
        }
        cr.stroke();

        cr.setSourceRGBA(1, 1, 1, 1);
        cr.arc(0, 0, Math.max(0.8, radius * 0.18), 0, TAU);
        cr.fill();
        surface.flush();
        return surface;
    }
}

export class GlaciaEngine {
    constructor(params = {}) {
        this.system = new ParticleSystem(params);
        this._sprites = new SpriteCache(params.scale ?? 1);
    }

    configure(params) {
        this.system.configure(params);
    }

    step(dt) {
        this.system.step(dt);
    }

    takeLandings() {
        return this.system.takeLandings();
    }

    // El anfitrión limpia la superficie antes del repintado: St.DrawingArea lo
    // hace con CAIRO_OPERATOR_CLEAR, así que no se repinta un fondo transparente
    // (en HiDPI eso es un relleno de pantalla completa por fotograma).
    draw(cr, width, height) {
        this.system.resize(width, height);
        const wind = this.system.wind;

        for (const particle of this.system.particles) {
            if (particle.kind === RAIN) {
                cr.setLineWidth(Math.max(1, particle.size * 0.35));
                cr.setLineCap(cairo.LineCap.ROUND);
                cr.setSourceRGBA(0.72, 0.84, 1.0, particle.alpha);
                cr.moveTo(particle.x, particle.y);
                cr.lineTo(particle.x - wind * 0.08, particle.y + particle.size * 5);
                cr.stroke();
                continue;
            }

            const sprite = this._sprites.flake(particle.size);
            const [spriteScale] = sprite.getDeviceScale();
            const radius = sprite.getWidth() / spriteScale / 2;
            cr.save();
            cr.translate(particle.x, particle.y);
            cr.rotate(particle.phase * 0.5);
            cr.setSourceSurface(sprite, -radius, -radius);
            cr.paintWithAlpha(particle.alpha);
            cr.restore();
        }
    }
}
