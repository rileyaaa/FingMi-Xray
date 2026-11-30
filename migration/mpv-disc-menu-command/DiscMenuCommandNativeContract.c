#include <assert.h>
#include <math.h>
#include <stdio.h>
#include "disc-menu-command.h"
int main(void) {
    int count = 0;
    for (int expected = -1; expected < 5; expected++) {
        for (int playing = -1; playing < 5; playing++) {
            assert(disc_menu_entry_matches(expected, playing) == (expected > 0 && expected == playing));
            count++;
        }
    }
    for (unsigned b = 0; b < 32; b++) {
        bool have = b & 1, failed = b & 2, opening = b & 4, supported = b & 8, active = b & 16;
        assert(disc_menu_can_submit(have, failed, opening, supported, active) ==
               (have && !failed && (opening ? supported : active)));
        count++;
    }
    int x, y;
    assert(disc_menu_map_point(50, 50, 0,0,100,100, 0,0,100,100, 100,100,0,false,720,480,&x,&y) && x==360 && y==240); count++;
    assert(disc_menu_map_point(100,100,0,0,100,100,0,0,100,100,100,100,0,false,720,480,&x,&y) && x==719 && y==479); count++;
    assert(!disc_menu_map_point(10,50,20,0,80,100,0,0,100,100,100,100,0,false,720,480,&x,&y)); count++;
    assert(disc_menu_map_point(0,0,0,0,100,100,25,25,75,75,100,100,0,false,720,480,&x,&y) && x==180 && y==120); count++;
    assert(!disc_menu_map_point(10,50,20,0,80,100,25,25,75,75,100,100,0,false,720,480,&x,&y)); count++;
    assert(disc_menu_map_point(25,50,0,0,100,100,0,0,100,200,200,100,90,false,720,480,&x,&y) && x==360 && y==360); count++;
    assert(disc_menu_map_point(25,25,0,0,100,100,0,0,100,100,100,100,180,false,720,480,&x,&y) && x==540 && y==360); count++;
    assert(disc_menu_map_point(25,25,0,0,100,100,0,0,100,100,100,100,270,true,720,480,&x,&y) && x==540 && y==360); count++;
    assert(!disc_menu_map_point(NAN,20,0,0,100,100,0,0,100,100,100,100,0,false,720,480,&x,&y)); count++;
    assert(!disc_menu_map_point(0,0,0,0,0,100,0,0,100,100,100,100,0,false,720,480,&x,&y)); count++;
    assert(!disc_menu_map_point(50,50,0,0,100,100,0,0,100,100,100,100,0,false,0,480,&x,&y)); count++;
    printf("PASS_DISC_MENU_COMMAND_NATIVE %d NOT_LIBMPV_RUNTIME\n", count);
}
