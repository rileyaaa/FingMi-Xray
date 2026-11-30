#include <assert.h>
#include <stdbool.h>
#include <stdio.h>
struct stream_nav_state {
    bool menu_supported, menu_active, nav_active, still_active, transition_pending, drain_pending, failed;
};
#include "disc-menu-owner.h"
int main(void) {
    int checks = 0;
    for (unsigned bits = 0; bits < 128; ++bits) {
        struct stream_nav_state nav = {
            .menu_supported = !!(bits & 1), .menu_active = !!(bits & 2),
            .nav_active = !!(bits & 4), .still_active = !!(bits & 8),
            .transition_pending = !!(bits & 16), .drain_pending = !!(bits & 32),
            .failed = !!(bits & 64),
        };
        unsigned expected = (bits & 64) ? 0 : (bits & 7) | ((bits & 56) ? 8 : 0);
        assert(disc_menu_owner_flags(&nav, true) == expected); ++checks;
        assert(disc_menu_owner_flags(&nav, false) == 0); ++checks;
    }
    printf("PASS_DISC_MENU_NATIVE_FLAGS %d NOT_LIBMPV_RUNTIME\n", checks);
}
