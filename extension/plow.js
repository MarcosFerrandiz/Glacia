// Quitanieves: vehículo vectorial que cruza la pantalla retirando la nieve.
//
// El actor es pequeño; la lógica de limpieza vive en update() y usa el mismo
// heightmap que la pala (pile.scoop), así que el rastro queda limpio de verdad.

import cairo from 'gi://cairo';

const TAU = Math.PI * 2;

export const PLOW_ACTOR_WIDTH = 180;
export const PLOW_ACTOR_HEIGHT = 110;
export const PLOW_FEET = 96;

export class SnowPlow {
    constructor({width = 1920, speed = 160} = {}) {
        this.width = width;
        this.speed = speed;
        this.dir = Math.random() < 0.5 ? 1 : -1;
        this.x = this.dir > 0 ? -120 : width + 120;
        this.phase = Math.random() * 6;
        this.dead = false;
    }

    update(dt, pile) {
        this.x += this.dir * this.speed * dt;
        this.phase += dt * 9;
        if (pile)
            pile.scoop(this.x + this.dir * 42, 48, 2.0);
        if (this.x < -220 || this.x > this.width + 220)
            this.dead = true;
    }
}

function ellipse(cr, x, y, rx, ry) {
    cr.save();
    cr.translate(x, y);
    cr.scale(rx, ry);
    cr.arc(0, 0, 1, 0, TAU);
    cr.restore();
}

function roundRect(cr, x, y, width, height, radius) {
    radius = Math.min(radius, width / 2, height / 2);
    cr.newSubPath();
    cr.arc(x + width - radius, y + radius, radius, -Math.PI / 2, 0);
    cr.arc(x + width - radius, y + height - radius, radius, 0, Math.PI / 2);
    cr.arc(x + radius, y + height - radius, radius, Math.PI / 2, Math.PI);
    cr.arc(x + radius, y + radius, radius, Math.PI, 1.5 * Math.PI);
    cr.closePath();
}

function wheel(cr, x, y, radius, phase) {
    cr.setSourceRGBA(0.09, 0.11, 0.14, 1.0);
    ellipse(cr, x, y, radius, radius);
    cr.fill();
    cr.setSourceRGBA(0.18, 0.22, 0.28, 1.0);
    ellipse(cr, x, y, radius * 0.62, radius * 0.62);
    cr.fill();
    cr.setSourceRGBA(0.72, 0.78, 0.86, 1.0);
    ellipse(cr, x, y, radius * 0.30, radius * 0.30);
    cr.fill();
    cr.setSourceRGBA(0.55, 0.62, 0.72, 0.9);
    cr.setLineWidth(1.4);
    for (let i = 0; i < 4; i++) {
        const angle = phase + i * Math.PI / 2;
        cr.moveTo(x + Math.cos(angle) * radius * 0.30, y + Math.sin(angle) * radius * 0.30);
        cr.lineTo(x + Math.cos(angle) * radius * 0.58, y + Math.sin(angle) * radius * 0.58);
        cr.stroke();
    }
}

export function drawSnowPlow(cr, plow, cx, feet) {
    const phase = plow.phase;

    cr.save();
    cr.translate(cx, feet);
    cr.scale(plow.dir, 1);

    // sombra
    cr.setSourceRGBA(0.05, 0.08, 0.12, 0.20);
    ellipse(cr, 0, 3, 60, 6.5);
    cr.fill();

    // humo del escape
    for (let i = 0; i < 3; i++) {
        const t = ((phase * 0.55 + i * 0.33) % 1.0);
        cr.setSourceRGBA(0.55, 0.62, 0.72, 0.22 * (1.0 - t));
        ellipse(cr, -58 - t * 13, -38 - t * 20, 4.5 + t * 6, 4.0 + t * 5);
        cr.fill();
    }

    // ruedas
    wheel(cr, -36, -10, 10, phase);
    wheel(cr, 15, -10, 10, phase);

    // chasis
    cr.setSourceRGBA(0.20, 0.23, 0.28, 1.0);
    roundRect(cr, -56, -17, 92, 7, 2);
    cr.fill();

    // caja
    const body = new cairo.LinearGradient(0, -34, 0, -12);
    body.addColorStopRGBA(0.0, 0.93, 0.42, 0.30, 1.0);
    body.addColorStopRGBA(1.0, 0.76, 0.24, 0.16, 1.0);
    cr.setSource(body);
    roundRect(cr, -54, -33, 54, 21, 3);
    cr.fill();
    cr.setSourceRGBA(0.42, 0.12, 0.09, 0.75);
    cr.setLineWidth(1.1);
    roundRect(cr, -54, -33, 54, 21, 3);
    cr.stroke();

    // franja reflectante de la caja
    cr.setSourceRGBA(1.0, 0.86, 0.45, 0.9);
    cr.rectangle(-50, -23, 46, 2.6);
    cr.fill();
    for (let i = 0; i < 6; i++) {
        cr.setSourceRGBA(0.95, 0.96, 0.98, 0.75);
        cr.rectangle(-50 + i * 8, -27.5, 4.5, 1.6);
        cr.fill();
    }

    // cabina
    cr.setSource(body);
    cr.newSubPath();
    cr.moveTo(0, -33);
    cr.lineTo(8, -48);
    cr.lineTo(28, -48);
    cr.lineTo(33, -33);
    cr.lineTo(33, -13);
    cr.lineTo(0, -13);
    cr.closePath();
    cr.fill();
    cr.setSourceRGBA(0.42, 0.12, 0.09, 0.75);
    cr.setLineWidth(1.1);
    cr.stroke();

    // ventana
    cr.setSourceRGBA(0.13, 0.20, 0.30, 1.0);
    cr.newSubPath();
    cr.moveTo(6, -32);
    cr.lineTo(11, -44);
    cr.lineTo(25, -44);
    cr.lineTo(29, -32);
    cr.closePath();
    cr.fill();
    cr.setSourceRGBA(0.60, 0.78, 0.95, 0.35);
    cr.newSubPath();
    cr.moveTo(8, -33);
    cr.lineTo(12, -42);
    cr.lineTo(17, -42);
    cr.lineTo(13, -33);
    cr.closePath();
    cr.fill();

    // techo y baliza
    cr.setSourceRGBA(0.86, 0.30, 0.22, 1.0);
    roundRect(cr, 6, -51, 25, 4, 2);
    cr.fill();
    const blink = Math.sin(phase * 2.6) > 0.15;
    if (blink) {
        cr.setSourceRGBA(1.0, 0.62, 0.15, 0.22);
        ellipse(cr, 18, -57, 12, 10);
        cr.fill();
    }
    cr.setSourceRGBA(blink ? 1.0 : 0.55, blink ? 0.72 : 0.42, 0.15, 1.0);
    roundRect(cr, 14, -56, 8, 5, 2);
    cr.fill();

    // faro delantero
    cr.setSourceRGBA(1.0, 0.93, 0.65, 1.0);
    cr.rectangle(30, -27, 5, 4);
    cr.fill();

    // pala
    const steel = new cairo.LinearGradient(40, -40, 58, 0);
    steel.addColorStopRGBA(0.0, 0.86, 0.91, 0.97, 1.0);
    steel.addColorStopRGBA(0.55, 0.62, 0.70, 0.80, 1.0);
    steel.addColorStopRGBA(1.0, 0.42, 0.50, 0.60, 1.0);
    cr.setSource(steel);
    cr.newSubPath();
    cr.moveTo(38, -2);
    cr.curveTo(40, -16, 46, -30, 55, -38);
    cr.lineTo(61, -30);
    cr.curveTo(54, -22, 51, -12, 50, -1);
    cr.closePath();
    cr.fill();
    cr.setSourceRGBA(0.28, 0.35, 0.46, 0.7);
    cr.setLineWidth(1.2);
    cr.stroke();
    cr.setSourceRGBA(1.0, 0.72, 0.25, 0.95);
    cr.setLineWidth(2.2);
    cr.moveTo(55, -38);
    cr.lineTo(61, -30);
    cr.stroke();

    // nieve empujada delante de la pala
    const wave = (Math.sin(phase * 1.6) + 1.0) / 2.0;
    cr.setSourceRGBA(0.94, 0.97, 1.0, 0.92);
    cr.newSubPath();
    cr.moveTo(58, 0);
    cr.curveTo(62 + wave * 4, -10, 61 + wave * 7, -24, 53, -33);
    cr.curveTo(57, -19, 57, -8, 58, 0);
    cr.closePath();
    cr.fill();
    cr.setSourceRGBA(0.80, 0.89, 1.0, 0.55);
    cr.setLineWidth(1.0);
    cr.stroke();

    // salpicaduras
    for (let i = 0; i < 4; i++) {
        const t = (phase * 0.9 + i * 0.27) % 1.0;
        cr.setSourceRGBA(0.92, 0.96, 1.0, 0.65 * (1.0 - t));
        ellipse(cr, 62 + t * 16, -8 - t * 22 - i * 1.5, 1.8 + t * 2.2, 1.4 + t * 1.6);
        cr.fill();
    }

    // nieve sobre el techo
    cr.setSourceRGBA(0.96, 0.98, 1.0, 0.9);
    cr.newSubPath();
    cr.moveTo(-52, -33);
    cr.curveTo(-45, -37, -36, -35, -30, -33);
    cr.curveTo(-22, -35, -14, -34, -6, -33);
    cr.closePath();
    cr.fill();

    cr.restore();
}
