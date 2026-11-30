// SPDX-License-Identifier: LGPL-2.1-or-later
#ifndef MPV_DISC_MENU_OWNER_H
#define MPV_DISC_MENU_OWNER_H

// One VM snapshot, not three independently sampled properties.
static inline unsigned disc_menu_owner_flags(const struct stream_nav_state *nav, bool have)
{
    if (!have || nav->failed)
        return 0;
    return (nav->menu_supported ? 1u : 0u) |
           (nav->menu_active ? 2u : 0u) |
           (nav->nav_active ? 4u : 0u) |
           (nav->still_active || nav->transition_pending || nav->drain_pending ? 8u : 0u);
}
#endif
