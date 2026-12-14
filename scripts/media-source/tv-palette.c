// Test the functions actually compiled into v0.41.0's bitmap subtitle decoder.
#include <assert.h>
#include <stdio.h>
#include <stdbool.h>
#include <stdint.h>
#include "palette.h"

static uint32_t channel(unsigned n, unsigned a, unsigned quarter) {
    // Test exact quarter-step inputs. Round half up, saturate before applying alpha.
    unsigned adjusted = (n * quarter + 2) / 4;
    return (adjusted < 255 ? adjusted : 255) * a / 255;
}

int main(void) {
    int cases = 0;
    for (unsigned a = 0; a < 256; ++a) {
        for (unsigned q = 2; q <= 8; ++q) {
            for (unsigned gray = 0; gray < 2; ++gray) {
                uint32_t data[256];
                for (unsigned i = 0; i < 256; ++i)
                    data[i] = (a << 24) | (i << 16) | ((255 - i) << 8) | (i ^ 91);
                convert_pal(data, 256, gray, q / 4.f);
                for (unsigned i = 0; i < 256; ++i) {
                    unsigned mean = (255 + (i ^ 91)) / 3;
                    uint32_t r = channel(gray ? mean : i, a, q);
                    uint32_t g = channel(gray ? mean : 255 - i, a, q);
                    uint32_t b = channel(gray ? mean : (i ^ 91), a, q);
                    assert(data[i] == ((a << 24) | (r << 16) | (g << 8) | b));
                    ++cases;
                }
            }
        }
    }
    printf("OPEN_MPV_PALETTE %d RGB, gray, opacity and premultiplication checks\n", cases);
    return 0;
}
