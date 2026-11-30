/*
 * LD_PRELOAD shim equivalent to 0001-joystick-null-guard.patch, for stock
 * (distro) Doomsday 2.3.x builds. Doomsday calls SDL_JoystickName(NULL) when
 * no joystick is attached, which crashes on current SDL2 during game start.
 *
 *   cc -shared -fPIC -O2 -o sdl_joyname_shim.so sdl_joyname_shim.c -ldl
 *   LD_PRELOAD=$PWD/sdl_joyname_shim.so doomsday ...
 */
#define _GNU_SOURCE
#include <dlfcn.h>
#include <stddef.h>

typedef const char *(*joyname_fn)(void *);

const char *SDL_JoystickName(void *joystick)
{
    static joyname_fn real;
    const char *name;
    if (!joystick) return "";
    if (!real) real = (joyname_fn) dlsym(RTLD_NEXT, "SDL_JoystickName");
    if (!real) return "";
    name = real(joystick);
    return name ? name : "";
}
