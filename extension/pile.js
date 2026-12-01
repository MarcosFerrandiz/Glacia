// Acumulación de nieve: montículo inferior con heightmap suavizado (GJS).
//
// Modelo en dos capas: los aterrizajes aumentan un objetivo y la altura visible
// sube hacia él a velocidad limitada. Mismo modelo que
// src/glacia/engine/pile.py.

import cairo from 'gi://cairo';

const LANDING_WEIGHT = 0.7;
const SMOOTH_INTERVAL = 0.12;
const RISE_SPEED = 5.0;
const FALL_SPEED = 1.5;
const EDGE_THRESHOLD = 0.4;

export class SnowPile {
    constructor({width = 1920, maxHeight = 36, rate = 1.5, bins = 256} = {}) {
        this.width = Math.max(1, width);
        this.maxHeight = Math.max(0, maxHeight);
        this.rate = Math.max(0, rate);
        this.bins = Math.max(16, Math.trunc(bins));
        this._targets = new Array(this.bins).fill(0);
        this._heights = new Array(this.bins).fill(0);
        this._smoothAccumulated = 0;
    }

    resize(width) {
        width = Math.max(1, width);
        if (width === this.width)
            return;
        this.width = width;
        this._targets = new Array(this.bins).fill(0);
        this._heights = new Array(this.bins).fill(0);
    }

    configure({maxHeight = null, rate = null} = {}) {
        if (maxHeight !== null) {
            this.maxHeight = Math.max(0, maxHeight);
            this._targets = this._targets.map(value => Math.min(value, this.maxHeight));
            this._heights = this._heights.map(value => Math.min(value, this.maxHeight));
        }
        if (rate !== null)
            this.rate = Math.max(0, rate);
    }

    clear() {
        this._targets = new Array(this.bins).fill(0);
        this._heights = new Array(this.bins).fill(0);
    }

    heights() {
        return this._heights.slice();
    }

    targets() {
        return this._targets.slice();
    }

    total() {
        return this._targets.reduce((sum, value) => sum + value, 0);
    }

    visibleTotal() {
        return this._heights.reduce((sum, value) => sum + value, 0);
    }

    maxCurrent() {
        return Math.max(0, ...this._heights);
    }

    maxTarget() {
        return Math.max(0, ...this._targets);
    }

    addLanding(x, weight = 1) {
        if (this.maxHeight <= 0 || this.rate <= 0)
            return;
        const index = Math.min(
            Math.max(Math.trunc(x / this.width * this.bins), 0), this.bins - 1);
        const amount = this.rate * Math.max(0.02, weight) * LANDING_WEIGHT;
        for (const [offset, factor] of [[-1, 0.25], [0, 0.5], [1, 0.25]]) {
            const target = Math.min(Math.max(index + offset, 0), this.bins - 1);
            this._targets[target] = Math.min(
                this.maxHeight, this._targets[target] + amount * factor);
        }
    }

    heightAt(x) {
        const index = Math.min(
            Math.max(Math.trunc(x / this.width * this.bins), 0), this.bins - 1);
        return this._heights[index];
    }

    scoop(x, radius = 30, amount = 2.2) {
        if (this.maxHeight <= 0 || this.rate <= 0)
            return;
        const span = Math.max(1, Math.trunc(radius / this.width * this.bins));
        const center = Math.min(
            Math.max(Math.trunc(x / this.width * this.bins), 0), this.bins - 1);
        for (let offset = -span; offset <= span; offset++) {
            const index = center + offset;
            if (index < 0 || index >= this.bins)
                continue;
            const falloff = 0.5 * (1 + Math.cos(Math.PI * offset / span));
            const bite = amount * falloff;
            this._targets[index] = Math.max(0, this._targets[index] - bite);
            this._heights[index] = Math.max(0, this._heights[index] - bite);
        }
    }

    footprint(x, radius = 7, depth = 0.55) {
        if (this.maxHeight <= 0)
            return;
        const span = Math.max(1, Math.trunc(radius / this.width * this.bins));
        const center = Math.min(
            Math.max(Math.trunc(x / this.width * this.bins), 0), this.bins - 1);
        for (let offset = -span; offset <= span; offset++) {
            const index = center + offset;
            if (index < 0 || index >= this.bins)
                continue;
            const falloff = 0.5 * (1 + Math.cos(Math.PI * offset / span));
            const dent = depth * falloff;
            this._targets[index] = Math.max(0, this._targets[index] - dent);
            this._heights[index] = Math.max(0, this._heights[index] - dent);
        }
    }

    step(dt) {
        dt = Math.max(0, dt);
        if (dt === 0)
            return;

        this._smoothAccumulated += dt;
        if (this._smoothAccumulated >= SMOOTH_INTERVAL) {
            this._smoothAccumulated = 0;
            const targets = this._targets;
            const smoothed = targets.slice();
            for (let index = 1; index < targets.length - 1; index++)
                smoothed[index] = (targets[index - 1] + 2 * targets[index] + targets[index + 1]) / 4;
            this._targets = smoothed;
        }

        const rise = RISE_SPEED * dt;
        const fall = FALL_SPEED * dt;
        for (let index = 0; index < this._targets.length; index++) {
            const delta = this._targets[index] - this._heights[index];
            if (delta > 0)
                this._heights[index] += Math.min(delta, rise);
            else if (delta < 0)
                this._heights[index] += Math.max(delta, -fall);
        }
    }

    draw(cr, width, height) {
        if (this.maxCurrent() < 0.05 || width <= 1)
            return;

        const count = this.bins;
        const samples = count * 3;
        const points = [];
        for (let sample = 0; sample <= samples; sample++) {
            const position = sample / samples * (count - 1);
            const low = Math.floor(position);
            const high = Math.min(low + 1, count - 1);
            const fraction = position - low;
            const value = this._heights[low] * (1 - fraction) + this._heights[high] * fraction;
            points.push([sample / samples * width, height - value, value]);
        }

        cr.save();
        cr.newPath();
        cr.moveTo(0, height);
        for (const [x, y] of points)
            cr.lineTo(x, y);
        cr.lineTo(width, height);
        cr.closePath();

        const gradient = new cairo.LinearGradient(
            0, height - Math.max(this.maxCurrent(), 1), 0, height);
        gradient.addColorStopRGBA(0.0, 1.0, 1.0, 1.0, 0.96);
        gradient.addColorStopRGBA(0.55, 0.94, 0.97, 1.0, 0.95);
        gradient.addColorStopRGBA(1.0, 0.82, 0.90, 1.0, 0.92);
        cr.setSource(gradient);
        cr.fill();

        // borde solo donde hay nieve (nada de línea de lado a lado)
        cr.setLineWidth(1.2);
        cr.setLineCap(cairo.LineCap.ROUND);
        cr.setSourceRGBA(1.0, 1.0, 1.0, 0.9);
        let run = [];
        for (const [x, y, value] of points) {
            if (value > EDGE_THRESHOLD) {
                run.push([x, y]);
                continue;
            }
            if (run.length > 1) {
                cr.newPath();
                cr.moveTo(run[0][0], run[0][1]);
                for (const point of run.slice(1))
                    cr.lineTo(point[0], point[1]);
                cr.stroke();
            }
            run = [];
        }
        if (run.length > 1) {
            cr.newPath();
            cr.moveTo(run[0][0], run[0][1]);
            for (const point of run.slice(1))
                cr.lineTo(point[0], point[1]);
            cr.stroke();
        }
        cr.restore();
    }
}
