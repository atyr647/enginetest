// Two scrolling, mutually distorted layers of the water texture plus a
// moving specular sparkle term.
vec4 ProcessTexel()
{
	vec2 uv = vTexCoord.st;
	float t = timer;
	vec2 w1 = vec2(sin(uv.y * 12.566 + t * 1.3), cos(uv.x * 12.566 + t * 1.1)) * 0.014;
	vec2 w2 = vec2(cos(uv.y * 25.13 - t * 1.7), sin(uv.x * 18.85 + t * 1.9)) * 0.006;
	vec4 a = getTexel(uv + w1 + w2 + vec2(t * 0.015, t * 0.010));
	vec4 b = getTexel(uv * 1.37 - w1 * 1.5 + vec2(-t * 0.012, t * 0.017));
	vec4 c = mix(a, b, 0.5);
	float s1 = sin((uv.x + uv.y) * 41.0 + t * 3.0 + w1.x * 200.0);
	float s2 = sin((uv.x - uv.y) * 33.0 - t * 2.3 + w1.y * 200.0);
	float sparkle = pow(max(0.0, s1 * s2), 14.0);
	c.rgb += sparkle * vec3(0.35, 0.40, 0.42);
	return c;
}
