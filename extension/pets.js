// Mascotas de Glacia.
//
// Gato y pingüino usan tiras de sprites CC0 (assets/pets/<tipo>/); el yeti se
// dibuja con cairo para que no desentone con un sprite de 8 bits.
//
// Todas comparten el mismo contrato con la extensión:
//   update(dt, pile), draw(cr, ancho), react(), scare(), state, x, speed...

import cairo from 'gi://cairo';
import GLib from 'gi://GLib';

export const PET_ACTOR_WIDTH = 120;
export const PET_ACTOR_HEIGHT = 120;
export const PET_FEET = 102;

const TAU = Math.PI * 2;

const SPEED_SCALE = {cat: 1.33, penguin: 0.87, yeti: 1.0};

const YETI_FOOTPRINT = {radius: 9.0, depth: 0.55, offset: 12.0};

export function createPet(kind, options) {
    if (kind === 'cat' || kind === 'penguin')
        return new SpritePet(kind, options);
    return new YetiPet(options);
}

// ---------------------------------------------------------------------------
// base
// ---------------------------------------------------------------------------
class PetBase {
    constructor({width = 1920, speed = 30} = {}) {
        this.width = width;
        this.dir = Math.random() < 0.5 ? 1 : -1;
        this.x = this.dir > 0 ? -PET_ACTOR_WIDTH : width + PET_ACTOR_WIDTH;
        this.phase = Math.random() * TAU;
        this.stepAccumulated = 0;
        this.footSide = 1;
        this.state = 'walking';
        this.reaction = 0;
        this.reactionDuration = 0.9;
        this.reactionStyle = 'flip';
        this.fleeTimer = 0;
        this.dead = false;
        this.speedScale = 1.0;
        this.speed = speed;
        this.stepDistance = 18;
        this.footprint = {radius: 6.0, depth: 0.4, offset: 6.0};
    }

    get hop() {
        return this.state === 'reacting'
            ? Math.sin(this.reaction * Math.PI) * 22
            : 0;
    }

    update(dt, pile) {
        if (this.fleeTimer > 0)
            this.fleeTimer -= dt;

        const pace = this.fleeTimer > 0 ? 2.2 : 1.0;
        const speed = this.speed * pace;

        if (this.state === 'reacting') {
            this.reaction += dt / this.reactionDuration;
            if (this.reaction >= 1.0) {
                this.reaction = 0;
                this.state = 'walking';
            }
        } else {
            this.x += this.dir * speed * dt;
            this.stepAccumulated += speed * dt;
            if (this.stepAccumulated >= this.stepDistance && pile) {
                this.stepAccumulated = 0;
                this.footSide *= -1;
                pile.footprint(
                    this.x + this.footSide * this.footprint.offset,
                    this.footprint.radius,
                    this.footprint.depth);
            }
        }

        this.phase += dt * (this.state === 'reacting' ? 1.8 : 4.2 + speed * 0.06);

        if (this.x < -PET_ACTOR_WIDTH * 1.5 ||
            this.x > this.width + PET_ACTOR_WIDTH * 1.5)
            this.dead = true;
    }

    react() {
        if (this.state === 'reacting')
            return;
        this.state = 'reacting';
        this.reaction = 0;
    }

    scare() {
        this.fleeTimer = 1.8;
    }
}

// ---------------------------------------------------------------------------
// sprites externos (gato, pingüino)
// ---------------------------------------------------------------------------
class SpritePet extends PetBase {
    constructor(kind, {path, width, speed}) {
        super({width, speed});
        this.kind = kind;

        const dir = GLib.build_filenamev([path, 'assets', 'pets', kind]);
        this.manifest = readJson(GLib.build_filenamev([dir, 'manifest.json']));
        this.sheet = loadSurface(GLib.build_filenamev([dir, 'sheet.png']));

        this.speedScale = this.manifest.speedScale ?? 1.0;
        this.speed = speed * this.speedScale;
        this.height = this.manifest.displayHeight;
        this.frameWidth = this.manifest.frameWidth;
        this.frameHeight = this.manifest.frameHeight;
        this.frames = this.manifest.frames;
        this.fps = this.manifest.fps;
        this.facing = this.manifest.facing === 'left' ? -1 : 1;
        this.footprint = this.manifest.footprint;
        this.stepDistance = this.manifest.stepDistance ?? 16;
        this.idleFrame = this.manifest.idleFrame ?? 0;
        this.jumpFrame = this.manifest.jumpFrame ?? 0;
        this.reactionStyle = kind === 'penguin' ? 'wiggle' : 'flip';
        this.frame = 0;
    }

    update(dt, pile) {
        super.update(dt, pile);
        this.frame = (this.frame + dt * this.fps) % this.frames;
    }

    draw(cr, width) {
        const scale = this.height / this.frameHeight;
        const cx = width / 2;
        const feet = PET_FEET - this.hop;
        const facing = this.dir * this.facing;
        const progress = this.state === 'reacting' ? this.reaction : 0;
        const index = this.state === 'reacting'
            ? this.jumpFrame
            : Math.floor(this.frame);

        cr.save();
        if (progress > 0) {
            const centerY = feet - this.height / 2;
            cr.translate(cx, centerY);
            if (this.reactionStyle === 'flip')
                cr.rotate(progress * TAU);
            else
                cr.rotate(Math.sin(progress * Math.PI * 6) * 0.30);
            const pulse = 1 + Math.sin(progress * Math.PI) * 0.08;
            cr.scale(pulse, pulse);
            cr.translate(-cx, -centerY);
        }
        cr.translate(cx, feet);
        cr.scale(facing * scale, scale);
        cr.translate(-this.frameWidth / 2, -this.frameHeight);
        cr.setSourceSurface(this.sheet, -index * this.frameWidth, 0);
        cr.getSource().setFilter(cairo.Filter.NEAREST);
        cr.rectangle(0, 0, this.frameWidth, this.frameHeight);
        cr.fill();
        cr.restore();

        if (progress > 0.70)
            drawImpact(cr, cx, PET_FEET, progress, this.reactionStyle);
    }
}

// ---------------------------------------------------------------------------
// yeti vectorial
// ---------------------------------------------------------------------------
class YetiPet extends PetBase {
    constructor({width, speed}) {
        super({width, speed});
        this.kind = 'yeti';
        this.speedScale = SPEED_SCALE.yeti;
        this.speed = speed * this.speedScale;
        this.height = 79;
        this.footprint = YETI_FOOTPRINT;
        this.reactionStyle = 'roar';
        this.stepDistance = 26;
        this.blink = 0;
        this.nextBlink = 2.5 + Math.random() * 3;
        this.tail = null;
    }

    update(dt, pile) {
        super.update(dt, pile);
        this.nextBlink -= dt;
        if (this.nextBlink <= 0) {
            this.blink = 0.12;
            this.nextBlink = 2.5 + Math.random() * 3.5;
        }
        if (this.blink > 0)
            this.blink -= dt;
    }

    draw(cr, width) {
        const cx = width / 2;
        const feet = PET_FEET - this.hop;
        drawYeti(cr, this, cx, feet);
        if (this.state === 'reacting' && this.reaction > 0.70)
            drawImpact(cr, cx, PET_FEET, this.reaction, 'roar');
    }
}

// ---------------------------------------------------------------------------
// dibujo del yeti
// ---------------------------------------------------------------------------
function bodyPath(cr) {
    cr.newSubPath();
    cr.moveTo(-22, -4);
    cr.curveTo(-31, -12, -32, -30, -26, -44);
    cr.curveTo(-29, -50, -25, -56, -20, -57);
    cr.curveTo(-20, -62, -19, -66, -15, -68);
    cr.curveTo(-19, -74, -12, -79, 0, -79);
    cr.curveTo(12, -79, 19, -74, 15, -68);
    cr.curveTo(19, -66, 20, -62, 20, -57);
    cr.curveTo(25, -56, 29, -50, 26, -44);
    cr.curveTo(32, -30, 31, -12, 22, -4);
    cr.curveTo(10, 1, -10, 1, -22, -4);
    cr.closePath();
}

function facePath(cr) {
    cr.newSubPath();
    cr.moveTo(-13, -70);
    cr.curveTo(-15, -76, -7, -79, 0, -79);
    cr.curveTo(7, -79, 15, -76, 13, -70);
    cr.curveTo(15, -62, 9, -57, 0, -57);
    cr.curveTo(-9, -57, -15, -62, -13, -70);
    cr.closePath();
}

function tuft(cr, x, y, angle, length) {
    cr.save();
    cr.translate(x, y);
    cr.rotate(angle);
    cr.newSubPath();
    cr.moveTo(0, 0);
    quadTo(cr, length * 0.55, -length * 0.40, length, 0);
    quadTo(cr, length * 0.50, length * 0.22, 0, 0);
    cr.closePath();
    cr.fill();
    cr.restore();
}

function drawYeti(cr, pet, cx, feet) {
    const reacting = pet.state === 'reacting';
    const progress = pet.reaction;
    const jumping = reacting;
    const walk = Math.sin(pet.phase);
    const bob = jumping ? 0 : Math.abs(Math.cos(pet.phase)) * 1.2;
    const dir = pet.dir;

    // sombra
    cr.setSourceRGBA(0.06, 0.10, 0.16, 0.18);
    ellipse(cr, cx, feet + 2, 23, 4.6);
    cr.fill();

    // ondas expansivas del rugido (en el suelo, no suben con el salto)
    if (reacting) {
        for (let i = 0; i < 2; i++) {
            const p = Math.max(0, progress - i * 0.12);
            if (p <= 0 || p >= 1)
                continue;
            cr.setSourceRGBA(0.72, 0.84, 1.0, 0.45 * (1 - p));
            cr.setLineWidth(0.8 + 2.4 * (1 - p));
            ellipse(cr, cx, PET_FEET + 2, 12 + p * 52, 3.5 + p * 14);
            cr.stroke();
        }
    }

    cr.save();
    cr.translate(cx, feet - bob);

    // ---- piernas y pies (detrás del cuerpo) ----
    for (const side of [-1, 1]) {
        const stride = jumping ? 0 : Math.sin(pet.phase + (side > 0 ? Math.PI : 0)) * 3.2;
        const lift = jumping ? 3.5 : Math.max(0, Math.sin(pet.phase + (side > 0 ? Math.PI : 0))) * 2.6;
        const footX = side * 12 + stride;
        const footY = -2 - lift;

        cr.setLineCap(cairo.LineCap.ROUND);
        cr.setLineWidth(9.5);
        cr.setSourceRGBA(0.84, 0.89, 0.97, 1.0);
        cr.moveTo(side * 10, -20);
        cr.curveTo(side * 12, -14, footX - 1, -8, footX, footY - 2);
        cr.stroke();
        cr.setSourceRGBA(0.42, 0.52, 0.68, 0.35);
        cr.setLineWidth(1.1);
        cr.moveTo(side * 10, -20);
        cr.curveTo(side * 12, -14, footX - 1, -8, footX, footY - 2);
        cr.stroke();

        // pie
        cr.setSourceRGBA(0.93, 0.96, 1.0, 1.0);
        cr.newSubPath();
        cr.moveTo(footX - 7, footY + 1);
        cr.curveTo(footX - 7, footY - 4, footX + 6, footY - 4, footX + 7, footY + 1);
        cr.curveTo(footX + 7, footY + 3.5, footX - 7, footY + 3.5, footX - 7, footY + 1);
        cr.closePath();
        cr.fill();
        cr.setSourceRGBA(0.42, 0.52, 0.68, 0.35);
        cr.setLineWidth(1.0);
        cr.stroke();

        // garras
        cr.setSourceRGBA(0.30, 0.38, 0.52, 0.75);
        for (const claw of [-3.2, 0, 3.2]) {
            cr.newSubPath();
            cr.moveTo(footX + claw, footY - 1.5);
            cr.lineTo(footX + claw + 1.4, footY + 2.0);
            cr.lineTo(footX + claw - 1.4, footY + 2.0);
            cr.closePath();
            cr.fill();
        }
    }

    // ---- brazos (detrás del torso, delante del fondo) ----
    for (const side of [-1, 1]) {
        const swing = jumping
            ? -1.35
            : Math.sin(pet.phase + (side > 0 ? 0 : Math.PI)) * 0.32;
        cr.save();
        cr.translate(side * 20, -47);
        cr.rotate(side * (0.12 + swing));
        cr.newSubPath();
        cr.moveTo(-6.5, 0);
        cr.curveTo(-8, 10, -6.5, 19, -4.5, 25);
        cr.curveTo(-1, 28.5, 4, 28.5, 6, 24);
        cr.curveTo(7.5, 15, 6.5, 8, 5.5, 0);
        cr.closePath();
        cr.setSourceRGBA(0.92, 0.95, 1.0, 1.0);
        cr.fill();
        cr.setSourceRGBA(0.42, 0.52, 0.68, 0.35);
        cr.setLineWidth(1.1);
        cr.stroke();

        // garras de la mano
        cr.setSourceRGBA(0.30, 0.38, 0.52, 0.75);
        for (const claw of [-2.6, 0, 2.6]) {
            cr.newSubPath();
            cr.moveTo(claw, 24.5);
            cr.lineTo(claw + 1.2, 29.0);
            cr.lineTo(claw - 1.2, 29.0);
            cr.closePath();
            cr.fill();
        }
        cr.restore();
    }

    // ---- cuerpo ----
    const gradient = new cairo.LinearGradient(0, -79, 0, 0);
    gradient.addColorStopRGBA(0.0, 0.98, 0.99, 1.0, 1.0);
    gradient.addColorStopRGBA(0.55, 0.90, 0.94, 0.99, 1.0);
    gradient.addColorStopRGBA(1.0, 0.76, 0.84, 0.95, 1.0);
    cr.setSource(gradient);
    bodyPath(cr);
    cr.fill();
    cr.setSourceRGBA(0.42, 0.52, 0.68, 0.45);
    cr.setLineWidth(1.2);
    bodyPath(cr);
    cr.stroke();

    // mechones del contorno
    cr.setSourceRGBA(0.93, 0.96, 1.0, 1.0);
    for (const [x, y, angle, length] of [
        [-11, -77, -0.9, 5.5], [-4, -79, -0.35, 5.0], [4, -79, 0.35, 5.0],
        [11, -77, 0.9, 5.5], [-15, -68, -2.2, 4.5], [15, -68, 2.2, 4.5],
        [-20, -56, -2.6, 4.5], [20, -56, 2.6, 4.5], [-27, -45, -2.9, 5.0],
        [27, -45, 2.9, 5.0], [-31, -28, -3.2, 5.0], [31, -28, 3.2, 5.0],
        [-27, -12, 3.4, 4.5], [27, -12, -3.4, 4.5],
    ])
        tuft(cr, x, y, angle, length);

    // sombra interior del cuerpo (derecha)
    cr.save();
    bodyPath(cr);
    cr.clip();
    const shade = new cairo.LinearGradient(0, 0, 32, 0);
    shade.addColorStopRGBA(0.0, 0.72, 0.82, 0.95, 0.0);
    shade.addColorStopRGBA(1.0, 0.62, 0.74, 0.92, 0.22);
    cr.setSource(shade);
    cr.rectangle(0, -90, 34, 96);
    cr.fill();
    // luz de borde
    cr.setSourceRGBA(1.0, 1.0, 1.0, 0.55);
    cr.setLineWidth(1.6);
    cr.moveTo(-20, -8);
    cr.curveTo(-27, -20, -27, -38, -21, -48);
    cr.curveTo(-18, -54, -18, -60, -14, -64);
    cr.stroke();
    cr.restore();

    // ---- cara ----
    cr.setSourceRGBA(0.96, 0.98, 1.0, 1.0);
    facePath(cr);
    cr.fill();
    cr.setSourceRGBA(0.42, 0.52, 0.68, 0.30);
    cr.setLineWidth(1.0);
    facePath(cr);
    cr.stroke();

    // mejillas
    cr.setSourceRGBA(0.70, 0.80, 0.93, 0.35);
    ellipse(cr, -9, -64, 3.2, 2.2);
    cr.fill();
    ellipse(cr, 9, -64, 3.2, 2.2);
    cr.fill();

    // ojos
    const blink = pet.blink > 0;
    for (const side of [-1, 1]) {
        const ex = side * 6.4;
        if (blink) {
            cr.setSourceRGBA(0.20, 0.26, 0.36, 0.9);
            cr.setLineWidth(1.4);
            cr.setLineCap(cairo.LineCap.ROUND);
            cr.moveTo(ex - 3.4, -71.5);
            cr.lineTo(ex + 3.4, -71.5);
            cr.stroke();
        } else {
            cr.setSourceRGBA(1.0, 1.0, 1.0, 1.0);
            almond(cr, ex, -71.5, 4.4, 3.5);
            cr.fill();
            cr.setSourceRGBA(0.18, 0.30, 0.46, 0.35);
            cr.setLineWidth(0.8);
            almond(cr, ex, -71.5, 4.4, 3.5);
            cr.stroke();

            cr.setSourceRGBA(0.30, 0.62, 0.85, 1.0);
            ellipse(cr, ex, -71.4, 2.5, 2.7);
            cr.fill();
            cr.setSourceRGBA(0.05, 0.08, 0.12, 1.0);
            ellipse(cr, ex, -71.4, 1.3, 1.5);
            cr.fill();
            cr.setSourceRGBA(1.0, 1.0, 1.0, 0.95);
            ellipse(cr, ex - 0.9, -72.5, 0.9, 1.0);
            cr.fill();
        }

        // ceja
        cr.setSourceRGBA(0.38, 0.46, 0.60, 0.85);
        cr.setLineWidth(1.9);
        cr.setLineCap(cairo.LineCap.ROUND);
        cr.moveTo(ex - 4.4, -76.2);
        quadTo(cr, ex, -77.6, ex + 4.4, -76.0);
        cr.stroke();
    }

    // nariz
    cr.setSourceRGBA(0.22, 0.28, 0.38, 1.0);
    cr.newSubPath();
    cr.moveTo(-3.0, -64.5);
    quadTo(cr, 0, -62.0, 3.0, -64.5);
    quadTo(cr, 0, -60.4, -3.0, -64.5);
    cr.closePath();
    cr.fill();

    // boca
    cr.setSourceRGBA(0.20, 0.26, 0.36, 0.9);
    cr.setLineWidth(1.5);
    cr.setLineCap(cairo.LineCap.ROUND);
    if (jumping) {
        cr.newSubPath();
        cr.moveTo(-5.5, -58.0);
        quadTo(cr, 0, -53.0, 5.5, -58.0);
        cr.closePath();
        cr.setSourceRGBA(0.16, 0.20, 0.28, 0.95);
        cr.fill();
        cr.setSourceRGBA(1.0, 1.0, 1.0, 0.95);
        for (const side of [-1, 1]) {
            cr.newSubPath();
            cr.moveTo(side * 3.4, -57.6);
            cr.lineTo(side * 2.2, -54.6);
            cr.lineTo(side * 4.6, -54.6);
            cr.closePath();
            cr.fill();
        }
    } else {
        cr.moveTo(-5.0, -58.0);
        quadTo(cr, 0, -54.8, 5.0, -58.0);
        cr.stroke();
        // colmillos
        cr.setSourceRGBA(1.0, 1.0, 1.0, 0.95);
        for (const side of [-1, 1]) {
            cr.newSubPath();
            cr.moveTo(side * 3.2, -57.4);
            cr.lineTo(side * 2.3, -55.2);
            cr.lineTo(side * 4.1, -55.2);
            cr.closePath();
            cr.fill();
        }
    }

    // pelo del pecho
    cr.setSourceRGBA(1.0, 1.0, 1.0, 0.55);
    cr.setLineWidth(1.1);
    cr.setLineCap(cairo.LineCap.ROUND);
    for (const [sx, sy] of [[-7, -44], [-2, -39], [3, -43], [-5, -33], [2, -30], [7, -36]]) {
        cr.moveTo(sx, sy);
        quadTo(cr, sx + 2.2, sy - 3.4, sx + 3.6, sy - 6.0);
        cr.stroke();
    }

    cr.restore();
}

// ---------------------------------------------------------------------------
// utilidades de dibujo
// ---------------------------------------------------------------------------
function ellipse(cr, x, y, rx, ry) {
    cr.save();
    cr.translate(x, y);
    cr.scale(rx, ry);
    cr.arc(0, 0, 1, 0, TAU);
    cr.restore();
}

function almond(cr, x, y, rx, ry) {
    cr.newSubPath();
    cr.moveTo(x - rx, y);
    quadTo(cr, x, y - ry * 1.6, x + rx, y);
    quadTo(cr, x, y + ry * 1.6, x - rx, y);
    cr.closePath();
}

function quadTo(cr, cx, cy, x, y) {
    // cairo de GJS no expone curvas cuadráticas: se convierten a cúbicas.
    const [x0, y0] = cr.getCurrentPoint();
    cr.curveTo(
        x0 + (cx - x0) * 2 / 3, y0 + (cy - y0) * 2 / 3,
        x + (cx - x) * 2 / 3, y + (cy - y) * 2 / 3,
        x, y);
}

function sparkle(cr, x, y, radius) {
    cr.newSubPath();
    cr.moveTo(x, y - radius);
    cr.lineTo(x + radius * 0.32, y);
    cr.lineTo(x, y + radius);
    cr.lineTo(x - radius * 0.32, y);
    cr.closePath();
    cr.fill();
}

function drawImpact(cr, cx, feet, progress, style) {
    const t = Math.min(1.0, Math.max(0.0, (progress - 0.70) / 0.30));
    const alpha = 1.0 - t;
    for (let i = 0; i < 6; i++) {
        const angle = (i / 6) * TAU + 0.4;
        const distance = 6 + t * (style === 'wiggle' ? 28 : 24);
        const x = cx + Math.cos(angle) * distance;
        const y = feet + Math.sin(angle) * distance * 0.26;
        if (style === 'wiggle') {
            cr.setSourceRGBA(0.80, 0.90, 1.0, 0.80 * alpha);
            sparkle(cr, x, y, 2.4 + t * 1.8);
        } else {
            cr.setSourceRGBA(0.84, 0.88, 0.96, 0.42 * alpha);
            ellipse(cr, x, y, 3.0 + t * 2.4, 1.5 + t * 1.1);
            cr.fill();
        }
    }
}


function readJson(file) {
    const [ok, bytes] = GLib.file_get_contents(file);
    if (!ok)
        throw new Error(`No se pudo leer ${file}`);
    return JSON.parse(new TextDecoder('utf-8').decode(bytes));
}

function loadSurface(file) {
    // cairo carga el PNG directamente y premultiplica el alfa.
    return cairo.ImageSurface.createFromPNG(file);
}
