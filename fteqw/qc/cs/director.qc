/*
 * Director: fixed named shots (info_shot) and a Catmull-Rom spline flythrough
 * along the info_campath points.
 */

entity(string name) find_shot =
{
	entity e;
	for (e = shots; e; e = e.chain)
		if (e.targetname == name)
			return e;
	return world;
};

float(float a) anglenorm =
{
	a = a - 360 * floor(a / 360);
	if (a > 180)
		a -= 360;
	return a;
};

vector(vector p0, vector p1, vector p2, vector p3, float t) catmull =
{
	float t2 = t * t;
	float t3 = t2 * t;
	return 0.5 * ((2 * p1) + (p2 - p0) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t2 + (3 * p1 - p0 - 3 * p2 + p3) * t3);
};

// unwrap yaw/pitch relative to a reference so splines take the short way round
vector(vector a, vector ref) unwrap =
{
	a_x = ref_x + anglenorm(a_x - ref_x);
	a_y = ref_y + anglenorm(a_y - ref_y);
	a_z = ref_z + anglenorm(a_z - ref_z);
	return a;
};

float(float i) clampidx =
{
	if (i < 0) return 0;
	if (i > numpath - 1) return numpath - 1;
	return i;
};

// fills view_org/view_ang for flythrough time t; returns FALSE when finished
vector fly_org, fly_ang;
float(float t) campath_eval =
{
	if (numpath < 2)
		return FALSE;
	float total = path_ent[numpath - 1].sc_time;
	if (t > total)
	{
		if (!autocvar_sc_flyloop)
			return FALSE;
		t = t - total * floor(t / total);
	}
	float i = 0;
	while (i < numpath - 2)
	{
		if (path_ent[i + 1].sc_time >= t)
			break;
		i++;
	}
	float seg = path_ent[i + 1].sc_time - path_ent[i].sc_time;
	float u = seg > 0 ? (t - path_ent[i].sc_time) / seg : 0;
	u = bound(0, u, 1);
	// ease in/out at both ends of the whole path only
	float i0 = clampidx(i - 1), i2 = clampidx(i + 1), i3 = clampidx(i + 2);
	fly_org = catmull(path_ent[i0].origin, path_ent[i].origin, path_ent[i2].origin, path_ent[i3].origin, u);
	vector a1 = path_ent[i].angles;
	vector a0 = unwrap(path_ent[i0].angles, a1);
	vector a2 = unwrap(path_ent[i2].angles, a1);
	vector a3 = unwrap(path_ent[i3].angles, a2);
	fly_ang = catmull(a0, a1, a2, a3, u);
	return TRUE;
};

// returns TRUE if the director overrides the camera; sets fly_org/fly_ang
float() director_view =
{
	caption = "";
	if (autocvar_sc_fly)
	{
		if (!fly_was)
			fly_start = time;
		fly_was = TRUE;
		if (campath_eval(fly_freeze >= 0 ? fly_freeze : (time - fly_start) * autocvar_sc_flyspeed))
		{
			caption = "flythrough";
			return TRUE;
		}
		cvar_set("sc_fly", "0");
	}
	fly_was = FALSE;

	string v = autocvar_sc_view;
	if (v != "" && v != "free")
	{
		entity s = find_shot(v);
		if (s)
		{
			fly_org = s.origin;
			fly_ang = s.angles;
			if (autocvar_sc_drift)
			{
				// slow "handheld" breathing so shots never look frozen
				fly_ang_x += 0.35 * sin(time * 0.43);
				fly_ang_y += 0.5 * sin(time * 0.31 + 1.0);
				fly_org_z += 0.8 * sin(time * 0.57);
			}
			caption = v;
			return TRUE;
		}
	}
	return FALSE;
};

void() director_cycle =
{
	// sc_next: step through the shots in map order
	entity e, pick = world;
	float found = FALSE;
	for (e = shots; e; e = e.chain)
	{
		if (found)
		{
			pick = e;
			break;
		}
		if (e.targetname == autocvar_sc_view)
			found = TRUE;
	}
	if (!pick)
		pick = shots;
	if (pick)
		cvar_set("sc_view", pick.targetname);
};
