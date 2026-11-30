/*
 * FTEQW showcase - client game (CSQC) shared definitions.
 */

// user-facing cvars (registered in CSQC_Init, documented in README / default.cfg)
var float autocvar_sc_fly = 0;          // 1 = run the campath flythrough
var float autocvar_sc_flyspeed = 1;     // flythrough playback speed
var float autocvar_sc_flyloop = 1;      // loop the flythrough
var string autocvar_sc_view = "";       // info_shot targetname ("" / "free" = noclip camera)
var float autocvar_sc_sun = 1;          // CSQC realtime sun light with orthographic shadowmap
var float autocvar_sc_sunscale = 1;
var float autocvar_sc_dlights = 1;      // swinging lantern + flame flicker lights
var float autocvar_sc_particles = 1;
var float autocvar_sc_fov = 0;          // 0 = use engine fov
var float autocvar_sc_hud = 0;          // tiny caption with current view name
var float autocvar_sc_drift = 1;        // subtle handheld drift on fixed shots

// entity extensions
.string targetname;
.float sc_phase;        // per-instance animation offset
.float sc_rate;         // emitter rate (events/second)
.float sc_accum;        // emitter accumulator
.float sc_effect;       // particle effect number
.float sc_light;        // dynamic light handle
.float sc_length;       // swing lantern chain length
.float sc_radius;
.vector sc_color;
.float sc_time;         // campath time
.float sc_index;        // campath index
.vector sc_base;        // anchor position

// scene lists
entity shots;           // chain of info_shot (via .chain)
entity emitters;        // chain of emitters
entity swingers;        // chain of swinging lanterns
float numpath;
// campath points sorted by time (entity array: vector arrays proved unreliable in id-format progs)
entity path_ent[32];

float world_ready;
float fly_start;
float fly_was;
var float sun_light = -1;
vector sun_dir;
string caption;

entity(string name) find_shot;

// automated screenshot tour (used by tools/render_shots.sh):
//   sc_autoshot "plaza water sunset"  -> visits each shot, waits sc_autoshot_delay seconds,
//   writes screenshots/<prefix><name>.png and quits after the last one.
var string autocvar_sc_autoshot = "";
var float autocvar_sc_autoshot_delay = 4;
var string autocvar_sc_autoshot_prefix = "";
float autoshot_idx;
float autoshot_next;
float autoshot_state;
var float fly_freeze = -1;
