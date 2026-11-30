/*
 * FTEQW showcase - server game (SSQC).
 * Deliberately tiny: the scene itself is built and rendered client-side by CSQC.
 * The server only provides a noclip "camera" player and keeps the baked lamp
 * lightstyle in sync with the realtime-lighting mode so lamps never double up.
 */

var float lamp_mode = -1;
var float autocvar_sc_bakedlamps = -1;  // -1 auto (follow r_shadow_realtime_world), 0 off, 1 on

void() main = {};
void() SetNewParms = {};
void() SetChangeParms = {};
void() ClientKill = {};
void() ClientDisconnect = {};
void() PlayerPostThink = {};

// Lightstyle 33 = every lamp/torch/brazier that also exists as a realtime light in maps/plaza.rtlights.
void() update_lamp_style =
{
	float want = autocvar_sc_bakedlamps;
	if (want < 0)
		want = !cvar("r_shadow_realtime_world");
	if (want == lamp_mode)
		return;
	lamp_mode = want;
	lightstyle(33, want ? "m" : "a");
};

void() StartFrame =
{
	update_lamp_style();
};

void() worldspawn =
{
	precache_model("models/lantern.iqm");
	lightstyle(0, "m");
	lamp_mode = -1;
	update_lamp_style();
};

void() ClientConnect = {};

void() PutClientInServer =
{
	entity spot = find(world, classname, "info_player_start");
	self.classname = "player";
	self.movetype = MOVETYPE_NOCLIP;
	self.solid = SOLID_NOT;
	self.takedamage = 0;
	self.health = 100;
	self.flags = FL_CLIENT;
	self.view_ofs = '0 0 46';
	self.modelindex = 0;
	setsize(self, '-16 -16 -24', '16 16 32');
	if (spot)
	{
		setorigin(self, spot.origin + '0 0 24');
		self.angles = spot.angles;
	}
	self.v_angle = self.angles;
	self.fixangle = TRUE;
};

void() PlayerPreThink =
{
	// keep the camera player a free-flying noclip spectator
	self.movetype = MOVETYPE_NOCLIP;
	self.velocity = self.velocity * 0.9;
};

// --- map entities -------------------------------------------------------
// Everything decorative is spawned and animated by CSQC from the entity lump,
// so the server simply discards these.
void() info_player_start = {};
void() info_player_deathmatch = {};
void() light = { remove(self); };
void() misc_model = { remove(self); };
void() misc_emitter = { remove(self); };
void() misc_swinglantern = { remove(self); };
void() info_campath = { remove(self); };
void() info_shot = { remove(self); };
void() func_detail = { remove(self); };
