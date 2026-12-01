// Extensión de GNOME Shell para Glacia.
//
// GNOME (Mutter) no implementa zwlr_layer_shell_v1, así que una aplicación
// GTK4 no puede dibujar encima de las ventanas. La extensión vive dentro del
// shell: usa St.DrawingArea (pintado cairo sobre GPU) y `reactive: false`, por
// lo que no intercepta clics ni roba el foco.
//
//   overlay-mode = 'above'      -> Main.layoutManager.addChrome()  (sobre ventanas)
//   overlay-mode = 'background' -> backgroundGroup                 (bajo las ventanas)
//
// Dos capas independientes:
//   * partículas (nieve/lluvia) a pantalla completa;
//   * guirnalda de luces en una franja superior del alto justo.
//
// La configuración se lee del mismo esquema GSettings que usa la aplicación.

import Clutter from 'gi://Clutter';
import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import Meta from 'gi://Meta';
import Shell from 'gi://Shell';
import St from 'gi://St';

import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import {Extension} from 'resource:///org/gnome/shell/extensions/extension.js';

import {GlaciaEngine} from './engine.js';
import {BulbSprites, Garland, TOP_INSET, drawLights} from './lights.js';
import {SnowPile} from './pile.js';
import {SnowPlow, drawSnowPlow, PLOW_ACTOR_HEIGHT, PLOW_ACTOR_WIDTH, PLOW_FEET} from './plow.js';
import {createPet, PET_ACTOR_HEIGHT, PET_ACTOR_WIDTH, PET_FEET} from './pets.js';

const SCHEMA_ID = 'io.github.glacia.Glacia';

//: fotogramas por segundo de la capa de luces (más barata que la nieve)
const LIGHTS_FPS = 30;

const DEFAULTS = {
    kind: 'snow',
    intensity: 160,
    size: 2.5,
    speed: 70.0,
    wind: 0.0,
    paused: false,
    above: true,
    lightsEnabled: false,
    lightsPalette: 'classic',
    lightsScene: 'twinkle',
    lightsCount: 24,
    lightsBrightness: 1.0,
    lightsTwinkle: 1.0,
    lightsSag: 70.0,
    lightsTopMargin: 0.0,
    lightsBulbSize: 7.0,
    lightsSpans: 4,
    renderFps: 60,
    accumulate: true,
    accumulationHeight: 36.0,
    accumulationRate: 1.5,
    clearCount: 0,
    shovelMode: false,
    critterKind: 'cat',
    critterEnabled: true,
    critterInterval: 3.0,
    critterSpeed: 30.0,
    critterCall: 0,
    plowEnabled: true,
    plowInterval: 5.0,
};

//: claves cuyo cambio obliga a recrear actores (alto de la franja, capa)
const REBUILD_KEYS = [
    'above',
    'lightsEnabled',
    'lightsSag',
    'lightsTopMargin',
    'lightsBulbSize',
    'lightsSpans',
    'accumulate',
    'accumulation-height',
];

export default class GlaciaExtension extends Extension {
    enable() {
        this._settings = this._loadSettings();
        this._actors = [];
        this._timeline = null;
        this._last = 0;
        this._above = true;
        this._snapshot = {...DEFAULTS};
        this._warned = false;

        this._monitorsId = Main.layoutManager.connect(
            'monitors-changed', () => this._rebuild());

        this._particleInterval = 1 / 60;
        this._shovelLastUse = 0;
        this._critter = null;
        this._critterTimer = 0;
        this._plows = [];
        this._plowTimer = 0;
        this._piles = new Map();
        if (this._settings)
            this._settingsId = this._settings.connect('changed', () => this._onSettingsChanged());
        else
            this._settingsId = 0;

        this._rebuild();
    }

    disable() {
        if (this._monitorsId) {
            Main.layoutManager.disconnect(this._monitorsId);
            this._monitorsId = 0;
        }
        if (this._settings && this._settingsId) {
            this._settings.disconnect(this._settingsId);
            this._settingsId = 0;
        }
        this._stopTimeline();
        this._destroyActors();
        this._settings = null;
    }

    // -- configuración ------------------------------------------------------
    _loadSettings() {
        try {
            return new Gio.Settings({schema_id: SCHEMA_ID});
        } catch (error) {
            // Copia local del esquema, útil si aún no se instaló el paquete.
        }
        try {
            const schemaDir = GLib.build_filenamev([this.path, 'schemas']);
            const source = Gio.SettingsSchemaSource.new_from_directory(
                schemaDir, Gio.SettingsSchemaSource.get_default(), false);
            const schema = source.lookup(SCHEMA_ID, false);
            if (schema)
                return new Gio.Settings({settings_schema: schema});
        } catch (error) {
            logError(error, 'glacia: no se pudo cargar el esquema');
        }
        if (!this._warned) {
            this._warned = true;
            log('glacia: esquema io.github.glacia.Glacia no disponible; usando valores por defecto');
        }
        return null;
    }

    _params() {
        const settings = this._settings;
        if (!settings)
            return {...DEFAULTS};

        return {
            kind: 'snow',
            intensity: settings.get_int('intensity'),
            size: settings.get_double('size'),
            speed: settings.get_double('speed'),
            wind: settings.get_double('wind'),
            paused: settings.get_boolean('paused'),
            above: settings.get_string('overlay-mode') !== 'background',
            lightsEnabled: settings.get_boolean('lights-enabled'),
            lightsPalette: settings.get_string('lights-palette'),
            lightsScene: settings.get_string('lights-scene'),
            lightsCount: settings.get_int('lights-count'),
            lightsBrightness: settings.get_double('lights-brightness'),
            lightsTwinkle: settings.get_double('lights-twinkle'),
            lightsSag: settings.get_double('lights-sag'),
            lightsTopMargin: settings.get_double('lights-top-margin'),
            lightsBulbSize: settings.get_double('lights-bulb-size'),
            lightsSpans: settings.get_int('lights-spans'),
            renderFps: settings.get_int('render-fps'),
            accumulate: settings.get_boolean('accumulate'),
            accumulationHeight: settings.get_double('accumulation-height'),
            accumulationRate: settings.get_double('accumulation-rate'),
            clearCount: settings.get_uint('clear-count'),
            shovelMode: settings.get_boolean('shovel-mode'),
            critterKind: settings.get_string('critter-kind'),
            critterEnabled: settings.get_boolean('critter-enabled'),
            critterInterval: settings.get_double('critter-interval'),
            critterSpeed: settings.get_double('critter-speed'),
            critterCall: settings.get_uint('critter-call'),
            plowEnabled: settings.get_boolean('plow-enabled'),
            plowInterval: settings.get_double('plow-interval'),
        };
    }

    _onSettingsChanged() {
        const params = this._params();
        const rebuild = REBUILD_KEYS.some(key => params[key] !== this._snapshot[key]);

        if (rebuild) {
            this._rebuild();
            return;
        }

        this._particleInterval = 1 / Math.max(15, params.renderFps || 60);

        const clearPiles = params.clearCount !== this._snapshot.clearCount;
        if (clearPiles) {
            this._snapshot.clearCount = params.clearCount;
            this._spawnPlows();
        }
        if (params.plowInterval !== this._snapshot.plowInterval) {
            this._snapshot.plowInterval = params.plowInterval;
            this._plowTimer = Math.max(60, params.plowInterval * 60);
        }

        if (params.shovelMode !== this._snapshot.shovelMode) {
            for (const entry of this._actors) {
                if (entry.kind === 'accumulation')
                    this._applyShovel(entry, params.shovelMode);
            }
            this._shovelLastUse = params.shovelMode ? GLib.get_monotonic_time() : 0;
            this._snapshot.shovelMode = params.shovelMode;
            if (!params.shovelMode) {
                try {
                    global.display.set_cursor(Meta.Cursor.DEFAULT);
                } catch (error) {
                    // cursor no disponible
                }
            }
        }

        if (params.critterCall !== this._snapshot.critterCall) {
            this._snapshot.critterCall = params.critterCall;
            if (params.critterEnabled)
                this._spawnCritter();
        }

        if (params.critterKind !== this._snapshot.critterKind) {
            this._snapshot.critterKind = params.critterKind;
            if (this._critter)
                this._removeEntry(this._critter);
            if (params.critterEnabled && params.accumulate)
                this._spawnCritter();
        }

        for (const entry of this._actors) {
            if (entry.kind === 'pet' || entry.kind === 'plow')
                continue;
            if (entry.kind === 'accumulation') {
                if (params.kind !== 'snow')
                    entry.pile.clear();
                entry.pile.configure({
                    maxHeight: params.accumulationHeight,
                    rate: params.accumulationRate,
                });
                continue;
            }
            if (entry.kind === 'lights') {
                entry.garland.configure({
                    palette: params.lightsPalette,
                    count: params.lightsCount,
                });
                entry.drawParams.scene = params.lightsScene;
                entry.drawParams.brightness = params.lightsBrightness;
                entry.drawParams.twinkle = params.lightsTwinkle;
                entry.area.queue_repaint();
            } else {
                entry.engine.configure(params);
            }
        }
        this._last = 0;
    }

    // -- actores ------------------------------------------------------------
    _rebuild() {
        this._stopTimeline();
        this._destroyActors();

        const params = this._params();
        this._above = params.above;
        this._particleInterval = 1 / Math.max(15, params.renderFps || 60);
        this._piles = new Map();
        this._critter = null;
        this._critterTimer = Math.max(60, params.critterInterval * 60);
        this._plows = [];
        this._plowTimer = Math.max(60, params.plowInterval * 60);
        this._shovelLastUse = params.shovelMode ? GLib.get_monotonic_time() : 0;

        for (const monitor of Main.layoutManager.monitors) {
            const pile = params.accumulate
                ? new SnowPile({
                    width: monitor.width,
                    maxHeight: params.accumulationHeight,
                    rate: params.accumulationRate,
                })
                : null;
            if (pile)
                this._piles.set(monitor.index, pile);
            this._buildParticles(monitor, params, pile);
            if (pile)
                this._buildAccumulation(monitor, params, pile);
            // las luces van por encima de la acumulación: las capitas no la tapan
            if (params.lightsEnabled)
                this._buildLights(monitor, params);
        }

        this._snapshot = {...params};
        this._startTimeline();
    }

    _drawingArea(name, {interactive = false} = {}) {
        // St.DrawingArea es el camino estable para pintar con cairo dentro del
        // shell; el contexto se libera con $dispose() en cada repintado.
        const area = new St.DrawingArea({
            name,
            reactive: interactive,
            can_focus: false,
        });
        // El DND del shell usa Clutter.PickMode.ALL, que ignora `reactive`.
        // Esta bandera (la misma que usa el propio DND) saca al actor de
        // cualquier pick: se sigue dibujando pero los clics y los drops pasan.
        if (!interactive)
            Shell.util_set_hidden_from_pick(area, true);
        return area;
    }

    _buildParticles(monitor, params, pile = null) {
        const engine = new GlaciaEngine({
            ...params,
            width: monitor.width,
            height: monitor.height,
            scale: monitor.geometry_scale || 1,
            accumulate: params.accumulate,
        });

        const area = this._drawingArea('glacia-overlay');
        area.set_size(monitor.width, monitor.height);
        area.set_position(monitor.x, monitor.y);

        const entry = {
            kind: 'particles',
            actor: area,
            area,
            engine,
            pile,
            accumulated: 0,
            chrome: false,
        };

        area.connect('repaint', () => {
            if (entry.destroyed)
                return;
            const cr = area.get_context();
            if (!cr)
                return;
            // St.DrawingArea ya aplica device_scale: el contexto y el tamaño
            // devuelto están en píxeles lógicos. No hay que escalar aquí.
            const [width, height] = area.get_surface_size();
            if (width && height)
                engine.draw(cr, width, height);
            cr.$dispose();
        });

        this._addActor(entry);
        this._actors.push(entry);
    }

    _buildLights(monitor, params) {
        const garland = new Garland({
            width: monitor.width,
            count: params.lightsCount,
            sag: params.lightsSag,
            top: TOP_INSET,
            margin: 20,
            bulbSize: params.lightsBulbSize,
            palette: params.lightsPalette,
            spans: params.lightsSpans,
        });

        const area = this._drawingArea('glacia-lights');
        area.set_size(monitor.width, garland.stripHeight());
        // Arriba del todo, por encima del panel transparente.
        area.set_position(monitor.x, monitor.y + Math.max(0, params.lightsTopMargin));

        const entry = {
            kind: 'lights',
            actor: area,
            area,
            garland,
            sprites: new BulbSprites(monitor.geometry_scale || 1),
            time: 0,
            accumulated: 0,
            drawParams: {
                scene: params.lightsScene,
                brightness: params.lightsBrightness,
                twinkle: params.lightsTwinkle,
            },
            chrome: false,
        };

        area.connect('repaint', () => {
            if (entry.destroyed)
                return;
            const cr = area.get_context();
            if (!cr)
                return;
            const [width, height] = area.get_surface_size();
            if (width && height) {
                entry.garland.configure({width});
                drawLights(cr, entry.garland, entry.sprites, entry.time, entry.drawParams);
            }
            cr.$dispose();
        });

        this._addActor(entry);
        this._actors.push(entry);
    }

    _buildAccumulation(monitor, params, pile) {
        const strip = Math.max(8, Math.round(params.accumulationHeight)) + 12;
        const area = this._drawingArea('glacia-accumulation');
        area.set_size(monitor.width, strip);
        area.set_position(monitor.x, monitor.y + monitor.height - strip);

        const entry = {
            kind: 'accumulation',
            actor: area,
            area,
            pile,
            monitor,
            strip,
            accumulated: 0,
            shovel: false,
            dragging: false,
            chrome: false,
        };

        area.connect('repaint', () => {
            if (entry.destroyed)
                return;
            const cr = area.get_context();
            if (!cr)
                return;
            const [width, height] = area.get_surface_size();
            if (width && height)
                pile.draw(cr, width, height);
            cr.$dispose();
        });

        area.connect('button-press-event', (_actor, event) => this._onShovelPress(entry, event));
        area.connect('motion-event', (_actor, event) => this._onShovelMotion(entry, event));
        area.connect('button-release-event', () => {
            entry.dragging = false;
            return Clutter.EVENT_PROPAGATE;
        });
        area.connect('enter-event', () => {
            this._setShovelCursor(entry, true);
            return Clutter.EVENT_PROPAGATE;
        });
        area.connect('leave-event', () => {
            this._setShovelCursor(entry, false);
            return Clutter.EVENT_PROPAGATE;
        });

        this._addActor(entry);
        this._actors.push(entry);
        this._applyShovel(entry, params.shovelMode);
    }

    // -- pala ---------------------------------------------------------------
    _applyShovel(entry, enabled) {
        entry.shovel = enabled;
        try {
            Shell.util_set_hidden_from_pick(entry.actor, !enabled);
            entry.actor.reactive = enabled;
        } catch (error) {
            // actor ya destruido
        }
        if (!enabled)
            entry.dragging = false;
    }

    _setShovelCursor(entry, inside) {
        if (!entry.shovel)
            return;
        try {
            global.display.set_cursor(inside ? Meta.Cursor.CROSSHAIR : Meta.Cursor.DEFAULT);
        } catch (error) {
            // cursor no disponible
        }
    }

    _shovelLocalX(entry, event) {
        const [stageX] = event.get_coords();
        return Math.min(Math.max(stageX - entry.monitor.x, 0), entry.monitor.width);
    }

    _onShovelPress(entry, event) {
        if (!entry.shovel || entry.destroyed || event.get_button() !== 1)
            return Clutter.EVENT_PROPAGATE;
        entry.dragging = true;
        this._scoopAt(entry, this._shovelLocalX(entry, event));
        return Clutter.EVENT_STOP;
    }

    _onShovelMotion(entry, event) {
        if (!entry.shovel || !entry.dragging || entry.destroyed)
            return Clutter.EVENT_PROPAGATE;
        this._scoopAt(entry, this._shovelLocalX(entry, event));
        return Clutter.EVENT_STOP;
    }

    _scoopAt(entry, x) {
        entry.pile.scoop(x, 30, 2.6);
        this._shovelLastUse = GLib.get_monotonic_time();
        const critter = this._critter;
        if (critter && critter.monitor === entry.monitor &&
            Math.abs(critter.pet.x - x) < 70)
            critter.pet.scare();
        entry.area.queue_repaint();
    }

    _updateShovelTimeout(params) {
        if (!params.shovelMode)
            return;
        if (!this._shovelLastUse)
            this._shovelLastUse = GLib.get_monotonic_time();
        if (GLib.get_monotonic_time() - this._shovelLastUse > 60 * 1_000_000) {
            this._shovelLastUse = 0;
            try {
                this._settings.set_boolean('shovel-mode', false);
            } catch (error) {
                // sin settings
            }
        }
    }

    // -- mascota ------------------------------------------------------------
    _spawnCritter() {
        if (this._critter || !this._settings)
            return;
        const params = this._params();
        if (!params.critterEnabled || !params.accumulate)
            return;

        const monitor = Main.layoutManager.primaryMonitor;
        const pile = monitor ? this._piles?.get(monitor.index) : null;
        if (!monitor || !pile)
            return;

        let pet;
        try {
            pet = createPet(params.critterKind, {
                path: this.path,
                width: monitor.width,
                speed: params.critterSpeed,
            });
        } catch (error) {
            if (!this._petErrorLogged) {
                this._petErrorLogged = true;
                logError(error, 'glacia: no se pudo cargar la mascota');
            }
            return;
        }
        const area = this._drawingArea('glacia-pet', {interactive: true});
        area.set_size(PET_ACTOR_WIDTH, PET_ACTOR_HEIGHT);

        const entry = {
            kind: 'pet',
            actor: area,
            area,
            pet,
            pile,
            monitor,
            accumulated: 0,
            chrome: false,
        };

        area.connect('repaint', () => {
            if (entry.destroyed)
                return;
            const cr = area.get_context();
            if (!cr)
                return;
            const [width, height] = area.get_surface_size();
            if (width && height)
                pet.draw(cr, width);
            cr.$dispose();
        });

        area.connect('button-press-event', () => {
            pet.react();
            return Clutter.EVENT_STOP;
        });

        this._addActor(entry);
        this._actors.push(entry);
        this._critter = entry;
        this._positionCritter(entry);
        area.queue_repaint();
    }

    _positionCritter(entry) {
        try {
            const ground = entry.pile.heightAt(entry.pet.x);
            const x = entry.monitor.x + entry.pet.x - PET_ACTOR_WIDTH / 2;
            const y = entry.monitor.y + entry.monitor.height - ground - PET_FEET;
            entry.actor.set_position(x, y);
        } catch (error) {
            // actor destruido
        }
    }

    _updateCritter(dt, params) {
        if (!params.critterEnabled || !params.accumulate) {
            if (this._critter)
                this._removeEntry(this._critter);
            return;
        }
        if (this._critter) {
            this._critter.pet.speed = params.critterSpeed * this._critter.pet.speedScale;
            return;
        }
        this._critterTimer -= dt;
        if (this._critterTimer <= 0) {
            this._spawnCritter();
            this._critterTimer = Math.max(60, params.critterInterval * 60);
        }
    }

    _removeEntry(entry) {
        entry.destroyed = true;
        try {
            if (entry.chrome)
                Main.layoutManager.removeChrome(entry.actor);
            else {
                const parent = entry.actor.get_parent();
                if (parent)
                    parent.remove_child(entry.actor);
            }
            entry.actor.destroy();
        } catch (error) {
            // ya destruido
        }
        this._actors = this._actors.filter(other => other !== entry);
        if (entry.kind === 'plow')
            this._plows = this._plows.filter(other => other !== entry);
        if (this._critter === entry)
            this._critter = null;
    }

    // -- quitanieves --------------------------------------------------------
    _spawnPlows() {
        for (const entry of [...this._actors]) {
            if (entry.kind === 'accumulation')
                this._spawnPlow(entry);
        }
    }

    _spawnPlow(accumulation) {
        if (this._plows.some(entry => entry.monitor === accumulation.monitor))
            return;

        const plow = new SnowPlow({width: accumulation.monitor.width});
        const area = this._drawingArea('glacia-plow');
        area.set_size(PLOW_ACTOR_WIDTH, PLOW_ACTOR_HEIGHT);

        const entry = {
            kind: 'plow',
            actor: area,
            area,
            plow,
            pile: accumulation.pile,
            monitor: accumulation.monitor,
            accumulated: 0,
            chrome: false,
        };

        area.connect('repaint', () => {
            if (entry.destroyed)
                return;
            const cr = area.get_context();
            if (!cr)
                return;
            const [width, height] = area.get_surface_size();
            if (width && height)
                drawSnowPlow(cr, plow, width / 2, PLOW_FEET);
            cr.$dispose();
        });

        this._addActor(entry);
        this._actors.push(entry);
        this._plows.push(entry);
        this._positionPlow(entry);
        area.queue_repaint();
    }

    _positionPlow(entry) {
        try {
            const x = entry.monitor.x + entry.plow.x - PLOW_ACTOR_WIDTH / 2;
            const y = entry.monitor.y + entry.monitor.height - PLOW_FEET;
            entry.actor.set_position(x, y);
        } catch (error) {
            // actor destruido
        }
    }

    _updatePlowTimer(dt, params) {
        if (!params.plowEnabled)
            return;
        this._plowTimer -= dt;
        if (this._plowTimer > 0)
            return;
        this._plowTimer = Math.max(60, params.plowInterval * 60);
        const snowy = this._actors.some(entry =>
            entry.kind === 'accumulation' &&
            entry.pile.maxCurrent() >= 2.0);
        if (snowy)
            this._spawnPlows();
    }

    _addActor(entry) {
        if (this._above) {
            Main.layoutManager.addChrome(entry.actor, {
                affectsStruts: false,
                trackFullscreen: false,
            });
            entry.chrome = true;
            return;
        }

        const group = Main.layoutManager._backgroundGroup;
        if (group) {
            group.add_child(entry.actor);
        } else {
            Main.layoutManager.addChrome(entry.actor, {
                affectsStruts: false,
                trackFullscreen: false,
            });
            entry.chrome = true;
        }
    }

    _destroyActors() {
        const entries = this._actors;
        this._actors = [];
        for (const entry of entries) {
            entry.destroyed = true;
            try {
                if (entry.chrome)
                    Main.layoutManager.removeChrome(entry.actor);
                else {
                    const parent = entry.actor.get_parent();
                    if (parent)
                        parent.remove_child(entry.actor);
                }
            } catch (error) {
                // el actor ya no estaba en el árbol
            }
            try {
                entry.actor.destroy();
            } catch (error) {
                // ya destruido
            }
        }
        this._critter = null;
        this._plows = [];
    }

    _isAlive(entry) {
        if (entry.destroyed || !entry.actor)
            return false;
        try {
            return entry.actor.mapped;
        } catch (error) {
            return false;
        }
    }

    // -- animación ----------------------------------------------------------
    _startTimeline() {
        this._last = 0;
        // Sin ``actor`` (o un frame clock) Clutter 51 no avanza el timeline:
        // clutter_timeline_start() avisa y no llega ningún 'new-frame'.
        this._timeline = new Clutter.Timeline({
            actor: global.stage,
            duration: 1000,
            repeat_count: -1,
        });
        this._timeline.connect('new-frame', () => this._tick());
        this._timeline.start();
    }

    _stopTimeline() {
        if (this._timeline) {
            this._timeline.stop();
            this._timeline = null;
        }
        this._last = 0;
    }

    _tick() {
        const params = this._params();
        if (params.paused) {
            this._last = 0;
            return;
        }

        const now = GLib.get_monotonic_time() / 1e6;
        const dt = this._last ? Math.min(now - this._last, 0.05) : 1 / 60;
        this._last = now;

        for (const entry of this._actors) {
            if (!this._isAlive(entry))
                continue;
            try {
                this._tickEntry(entry, dt);
            } catch (error) {
                // un fallo puntual no debe congelar el resto de capas
                if (!entry.tickErrorLogged) {
                    entry.tickErrorLogged = true;
                    logError(error, `glacia: error animando ${entry.kind}`);
                }
            }
        }

        this._updateCritter(dt, params);
        this._updatePlowTimer(dt, params);
        this._updateShovelTimeout(params);

        if (this._actors.some(entry => entry.finished)) {
            for (const entry of [...this._actors]) {
                if (entry.finished)
                    this._removeEntry(entry);
            }
        }
    }

    _tickEntry(entry, dt) {
        if (entry.kind === 'plow') {
            entry.plow.update(dt, entry.pile);
            if (entry.plow.dead) {
                entry.finished = true;
                return;
            }
            this._positionPlow(entry);
            const critter = this._critter;
            if (critter && critter.monitor === entry.monitor &&
                Math.abs(critter.pet.x - entry.plow.x) < 100)
                critter.pet.scare();
            entry.accumulated += dt;
            if (entry.accumulated >= 1 / LIGHTS_FPS) {
                entry.accumulated = 0;
                entry.area.queue_repaint();
            }
            return;
        }

        if (entry.kind === 'pet') {
            entry.pet.update(dt, entry.pile);
            if (entry.pet.dead) {
                entry.finished = true;
                return;
            }
            this._positionCritter(entry);
            entry.accumulated += dt;
            if (entry.accumulated >= 1 / LIGHTS_FPS) {
                entry.accumulated = 0;
                entry.area.queue_repaint();
            }
            return;
        }

        if (entry.kind === 'lights') {
            entry.time += dt;
            entry.accumulated += dt;
            if (entry.accumulated >= 1 / LIGHTS_FPS) {
                entry.accumulated = 0;
                entry.area.queue_repaint();
            }
            return;
        }

        if (entry.kind === 'accumulation') {
            entry.accumulated += dt;
            if (entry.accumulated >= 1 / LIGHTS_FPS) {
                entry.accumulated = 0;
                entry.area.queue_repaint();
            }
            return;
        }

        entry.accumulated += dt;
        if (entry.accumulated < this._particleInterval)
            return;

        entry.engine.step(entry.accumulated);
        if (entry.pile) {
            const landings = typeof entry.engine.takeLandings === 'function'
                ? entry.engine.takeLandings()
                : [];
            for (const [x, weight] of landings)
                entry.pile.addLanding(x, weight);
            entry.pile.step(entry.accumulated);
        }
        entry.accumulated = 0;
        entry.area.queue_repaint();
    }
}
