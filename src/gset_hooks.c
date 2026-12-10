#include "t5600_shared.h"

#define EFI_SUCCESS   0ULL
#define EFI_NOT_READY 0x8000000000000006ULL
#define PALETTE_COUNT 248U

typedef struct {
    uint16_t Foreground;
    uint16_t Background;
    uint8_t  Flags;
    uint8_t  Pad;
} PEG_COLOR;

/* Linker-provided addresses inside stock GSet PE32+ image */
extern T5600_EFI_RUNTIME_SERVICES * volatile sym_gRT;
extern void * volatile sym_gMpPresentation;
extern void * volatile sym_gMpScreen;
extern void * volatile sym_gMainWindow;
extern const uint8_t sym_gStockPal[PALETTE_COUNT * 3U];

extern EFI_STATUS __attribute__((ms_abi)) Orig_ReadKey(void *KeyData, uint32_t Timeout);
extern void __attribute__((ms_abi)) Orig_Invalidate(void *Screen, const void *Rect);
extern void __attribute__((ms_abi)) Orig_SetPalette(void *Screen, int32_t Start, int32_t Count, const uint8_t *Pal);

static const T5600_EFI_GUID gT5600Guid = T5600_CUSTOM_GUID_INIT;
static const uint16_t gVarThemeName[]   = u"T5600Theme";
static const uint16_t gVarTimingsName[] = u"T5600PostTimings";

/* Global theme toggle accessed directly from gset_trampolines.S */
volatile uint8_t gTheme = 1U;
static uint8_t   gThemeInitialized = 0U;
static uint8_t   gDarkPalBuilt = 0U;
static uint8_t   gDarkPal[PALETTE_COUNT * 3U];

static PEG_COLOR gScratchTextColor;
static PEG_COLOR gScratchLineColor;

uint16_t __attribute__((ms_abi)) MapBgColor(uint16_t c) {
    switch (c) {
        case 0xFFFFU: return 0x18E4U; /* #181C20 elevated white panel -> dark slate */
        case 0xD6DDU:
        case 0xD6BAU:
        case 0xCE79U:
        case 0xDEFBU: return 0x10A3U; /* #101418 main blue-gray window canvas */
        case 0xC619U:
        case 0xC618U:
        case 0xBDF7U: return 0x2126U; /* #212430 button / 3D face */
        case 0xE71CU:
        case 0xE73CU:
        case 0xEF5DU:
        case 0xF79EU: return 0x31A8U; /* #313442 3D highlight bevel */
        case 0x8410U:
        case 0x7BEFU:
        case 0x9492U: return 0x4A6BU; /* #4A4C58 mid-gray bevel / inactive border */
        case 0x4208U:
        case 0x39E7U: return 0x2966U; /* #292C30 dark shadow bevel */
        case 0x0000U: return 0x0842U; /* #080810 deep dark shadow */
        case 0x00F1U: return 0x0A2FU; /* #084478 midnight Dell active blue */
        case 0x949FU: return 0x4B55U; /* #4A6AA8 muted title accent blue */
        default: break;
    }

    uint32_t r = ((uint32_t)(c >> 11) & 0x1FU) << 3;
    uint32_t g = ((uint32_t)(c >> 5) & 0x3FU) << 2;
    uint32_t b = ((uint32_t)c & 0x1FU) << 3;
    uint32_t mx = r;
    if (g > mx) mx = g;
    if (b > mx) mx = b;
    uint32_t mn = r;
    if (g < mn) mn = g;
    if (b < mn) mn = b;
    uint32_t sat = mx - mn;
    uint32_t luma = (r + g + g + b) >> 2;

    /* Smoothly remap Dell cool blue/cyan hover & active gradients (0xefbf..0xa6de, 0xe7bf..0x6dbb) */
    if (b >= r + 12U && luma >= 150U) {
        uint32_t t = (luma >= 255U) ? 0U : (255U - luma);
        uint32_t nr = 18U + (t >> 2);
        uint32_t ng = 42U + ((t * 5U) >> 3);
        uint32_t nb = 74U + t;
        if (nr > 42U) nr = 42U;
        if (ng > 92U) ng = 92U;
        if (nb > 152U) nb = 152U;
        return (uint16_t)(((nr >> 3) << 11) | ((ng >> 2) << 5) | (nb >> 3));
    }

    if (sat <= 40U) {
        if (luma >= 235U) return 0x18E4U;
        if (luma >= 195U) return 0x10A3U;
        if (luma >= 155U) return 0x2126U;
        if (luma >= 110U) return 0x39E9U;
        if (luma >= 50U)  return 0x2966U;
        return 0x0842U;
    }

    /* Guard against any stray pale pastel tint */
    if (luma >= 195U && sat < 110U) {
        uint32_t nr = 16U + (r >> 3);
        uint32_t ng = 20U + (g >> 3);
        uint32_t nb = 24U + (b >> 3);
        return (uint16_t)(((nr >> 3) << 11) | ((ng >> 2) << 5) | (nb >> 3));
    }

    if (b > r + 40U && b > g + 20U && luma > 130U) {
        return 0x0A2FU;
    }
    return c;
}

static uint16_t MapDellLogoColor(uint16_t c) {
    switch (c) {
        case 0xCEDDU: return 0x10A3U; /* match main #101418 dark canvas background */
        case 0xB63BU: return 0x0842U;
        case 0xBE7BU: return 0x0862U;
        case 0xC69CU: return 0x0882U;
        case 0xCEBCU: return 0x1083U;
        case 0xD6DDU: return 0x10C4U;
        case 0xD6FDU: return 0x18E5U;
        case 0xD71DU:
        case 0xDEFDU: return 0x1926U;
        case 0xDF1DU: return 0x2167U;
        case 0xDF3DU: return 0x21A8U;
        case 0xDF5EU: return 0x29EBU;
        case 0xE77EU: return 0x324DU;
        case 0xEF7EU: return 0x3AAEU;
        case 0xF79FU: return 0x4B52U;
        default:      return MapBgColor(c);
    }
}

void __attribute__((ms_abi)) DrawDarkDellLogo(
    void *scr,
    uint32_t where,
    uint64_t view_packed,
    const uint8_t *bmp
) {
    if (!scr || !bmp) {
        return;
    }
    uint16_t **scans = *(uint16_t ***)((uint8_t *)scr + 0x158U);
    if (!scans) {
        return;
    }

    int32_t wx = (int32_t)(int16_t)(where & 0xFFFFU);
    int32_t wy = (int32_t)(int16_t)((where >> 16) & 0xFFFFU);
    int32_t vl = (int32_t)(int16_t)(view_packed & 0xFFFFU);
    int32_t vt = (int32_t)(int16_t)((view_packed >> 16) & 0xFFFFU);
    int32_t vr = (int32_t)(int16_t)((view_packed >> 32) & 0xFFFFU);
    int32_t vb = (int32_t)(int16_t)((view_packed >> 48) & 0xFFFFU);

    if (vl < 0) vl = 0;
    if (vt < 0) vt = 0;
    if (vr > 1023) vr = 1023;
    if (vb > 767) vb = 767;
    if (vl > vr || vt > vb) {
        return;
    }

    int32_t w = (int32_t)*(const uint16_t *)(bmp + 2U);
    int32_t h = (int32_t)*(const uint16_t *)(bmp + 4U);
    const uint16_t *src = *(const uint16_t * const *)(bmp + 0x10U);
    if (!src || w <= 0 || h <= 0) {
        return;
    }

    for (int32_t row = 0; row < h; ++row) {
        int32_t py = wy + row;
        int32_t row_vis = (py >= vt && py <= vb);
        uint16_t *dst_row = row_vis ? scans[py] : (uint16_t *)0;
        int32_t col = 0;
        while (col < w) {
            uint16_t hdr = *src++;
            uint32_t is_lit = (hdr & 0x8000U) != 0U;
            int32_t run = (int32_t)(hdr & 0x7FFFU) + 1;
            if (is_lit) {
                if (dst_row) {
                    for (int32_t k = 0; k < run; ++k) {
                        uint16_t c = *src++;
                        int32_t px = wx + col + k;
                        if (px >= vl && px <= vr) {
                            dst_row[px] = MapDellLogoColor(c);
                        }
                    }
                } else {
                    src += run;
                }
            } else {
                uint16_t raw_c = *src++;
                if (dst_row) {
                    uint16_t mc = MapDellLogoColor(raw_c);
                    for (int32_t k = 0; k < run; ++k) {
                        int32_t px = wx + col + k;
                        if (px >= vl && px <= vr) {
                            dst_row[px] = mc;
                        }
                    }
                }
            }
            col += run;
        }
    }
}

static uint16_t MapTextFg(uint16_t fg) {
    if (fg == 0xFFFFU) {
        return 0xFFFFU;
    }

    uint32_t r = ((uint32_t)(fg >> 11) & 0x1FU) << 3;
    uint32_t g = ((uint32_t)(fg >> 5) & 0x3FU) << 2;
    uint32_t b = ((uint32_t)fg & 0x1FU) << 3;
    uint32_t mx = r;
    if (g > mx) mx = g;
    if (b > mx) mx = b;
    uint32_t mn = r;
    if (g < mn) mn = g;
    if (b < mn) mn = b;
    uint32_t sat = mx - mn;
    uint32_t luma = (r + g + g + b) >> 2;

    if (sat <= 32U && luma < 80U) {
        return 0xEF7DU; /* #EAECE8 off-white readable text */
    }
    if (sat <= 36U && luma <= 185U) {
        return 0x8C72U; /* #8C8C94 disabled / secondary text */
    }
    if (sat <= 36U && luma > 185U) {
        return 0xEF7DU;
    }
    if (b > r + 40U && luma < 145U) {
        return 0x5DDFU; /* #5CB8FF readable sky blue */
    }
    if (r > g + 50U && r > b + 50U) {
        return 0xFB2CU; /* #FF6460 bright coral red warning */
    }
    if (r > 160U && g > 120U && b < 90U) {
        return 0xFE86U; /* #FFD030 bright amber warning */
    }
    if (g > r + 40U && g > b + 40U) {
        return 0x5F2CU; /* #5CE460 bright green */
    }
    return fg;
}

PEG_COLOR * __attribute__((ms_abi)) MapPegColor(const PEG_COLOR *in) {
    gScratchTextColor.Foreground = MapTextFg(in->Foreground);
    gScratchTextColor.Background = MapBgColor(in->Background);
    gScratchTextColor.Flags      = in->Flags;
    gScratchTextColor.Pad        = 0U;
    return &gScratchTextColor;
}

PEG_COLOR * __attribute__((ms_abi)) MapLineColor(const PEG_COLOR *in) {
    gScratchLineColor.Foreground = MapTextFg(in->Foreground);
    gScratchLineColor.Background = MapBgColor(in->Background);
    gScratchLineColor.Flags      = in->Flags;
    gScratchLineColor.Pad        = 0U;
    return &gScratchLineColor;
}

static void build_dark_palette_once(void) {
    if (gDarkPalBuilt) {
        return;
    }
    const uint8_t *src = sym_gStockPal;
    for (uint32_t i = 0; i < PALETTE_COUNT; ++i) {
        if (i == 15U) {
            /* Keep mouse pointer bodies & crisp white 8-bit bitmap highlights white */
            gDarkPal[i * 3U + 0U] = 245U;
            gDarkPal[i * 3U + 1U] = 248U;
            gDarkPal[i * 3U + 2U] = 252U;
            continue;
        }
        if (i == 0U) {
            gDarkPal[i * 3U + 0U] = 8U;
            gDarkPal[i * 3U + 1U] = 10U;
            gDarkPal[i * 3U + 2U] = 14U;
            continue;
        }
        uint8_t r8 = src[i * 3U + 0U];
        uint8_t g8 = src[i * 3U + 1U];
        uint8_t b8 = src[i * 3U + 2U];
        uint16_t c565 = (uint16_t)(((r8 >> 3) << 11) | ((g8 >> 2) << 5) | (b8 >> 3));
        uint16_t mapped = MapBgColor(c565);
        if (mapped == c565) {
            gDarkPal[i * 3U + 0U] = r8;
            gDarkPal[i * 3U + 1U] = g8;
            gDarkPal[i * 3U + 2U] = b8;
        } else {
            uint8_t nr = (uint8_t)(((mapped >> 11) & 0x1FU) << 3);
            uint8_t ng = (uint8_t)(((mapped >> 5) & 0x3FU) << 2);
            uint8_t nb = (uint8_t)((mapped & 0x1FU) << 3);
            gDarkPal[i * 3U + 0U] = nr | (nr >> 5);
            gDarkPal[i * 3U + 1U] = ng | (ng >> 6);
            gDarkPal[i * 3U + 2U] = nb | (nb >> 5);
        }
    }
    gDarkPalBuilt = 1U;
}

static void apply_palette(void) {
    void *scr = sym_gMpScreen;
    if (!scr) {
        return;
    }
    if (gTheme) {
        build_dark_palette_once();
        Orig_SetPalette(scr, 0, (int32_t)PALETTE_COUNT, gDarkPal);
    } else {
        Orig_SetPalette(scr, 0, (int32_t)PALETTE_COUNT, sym_gStockPal);
    }
}

static void ensure_theme_loaded(void) {
    if (gThemeInitialized) {
        return;
    }
    gThemeInitialized = 1U;
    T5600_EFI_RUNTIME_SERVICES *rt = sym_gRT;
    if (rt && rt->GetVariable) {
        uint8_t val = 1U;
        uint64_t sz = 1ULL;
        uint32_t attr = 0U;
        if (rt->GetVariable(gVarThemeName, &gT5600Guid, &attr, &sz, &val) == EFI_SUCCESS && sz >= 1ULL) {
            gTheme = val ? 1U : 0U;
        }
    }
}

static uint32_t buf_str(char *buf, uint32_t pos, uint32_t cap, const char *s) {
    while (*s && pos + 1U < cap) {
        buf[pos++] = *s++;
    }
    return pos;
}

static uint32_t buf_tenths(char *buf, uint32_t pos, uint32_t cap, uint32_t ms) {
    uint32_t tenths = (ms + 50U) / 100U;
    uint32_t whole = tenths / 10U;
    uint32_t frac = tenths % 10U;
    char tmp[16];
    uint32_t n = 0U;

    if (whole == 0U) {
        tmp[n++] = '0';
    } else {
        while (whole > 0U && n < sizeof(tmp)) {
            tmp[n++] = (char)('0' + (whole % 10U));
            whole /= 10U;
        }
    }
    while (n > 0U && pos + 1U < cap) {
        buf[pos++] = tmp[--n];
    }
    if (pos + 2U < cap) {
        buf[pos++] = '.';
        buf[pos++] = (char)('0' + frac);
    }
    return pos;
}

uint32_t __attribute__((ms_abi)) Hook_BuildTitle(
    char *buf,
    uint32_t buf_sz,
    const char *fmt,
    const char *prod
) {
    (void)fmt;
    (void)prod;
    if (!buf || buf_sz == 0U) {
        return 0U;
    }

    ensure_theme_loaded();
    apply_palette();

    T5600_POST_TIMINGS tm;
    volatile uint8_t *z = (volatile uint8_t *)&tm;
    for (uint32_t i = 0; i < (uint32_t)sizeof(tm); ++i) {
        z[i] = 0U;
    }

    int have_timings = 0;
    T5600_EFI_RUNTIME_SERVICES *rt = sym_gRT;
    if (rt && rt->GetVariable) {
        uint64_t sz = sizeof(tm);
        uint32_t attr = 0U;
        if (rt->GetVariable(gVarTimingsName, &gT5600Guid, &attr, &sz, &tm) == EFI_SUCCESS &&
            sz == sizeof(tm) &&
            tm.Magic == T5600_POST_MAGIC &&
            tm.TscPerMs > 0U) {
            have_timings = 1;
        }
    }

    uint32_t pos = 0U;
    pos = buf_str(buf, pos, buf_sz, "T5600 A19 Custom 2.3");

    if (have_timings) {
        uint64_t now_ms64 = t5600_rdtsc() / (uint64_t)tm.TscPerMs;
        uint32_t f2_ms = (now_ms64 > 0xFFFFFFFFULL) ? 0xFFFFFFFFU : (uint32_t)now_ms64;
        pos = buf_str(buf, pos, buf_sz, " | PEI:");
        pos = buf_tenths(buf, pos, buf_sz, tm.PeiMs);
        if (tm.VideoMs) {
            pos = buf_str(buf, pos, buf_sz, " VID@");
            pos = buf_tenths(buf, pos, buf_sz, tm.VideoMs);
        }
        if (tm.StorageLastMs) {
            pos = buf_str(buf, pos, buf_sz, " STO@");
            pos = buf_tenths(buf, pos, buf_sz, tm.StorageLastMs);
        }
        pos = buf_str(buf, pos, buf_sz, " F2@");
        pos = buf_tenths(buf, pos, buf_sz, f2_ms);
        pos = buf_str(buf, pos, buf_sz, "s | F9:Theme");
    } else {
        pos = buf_str(buf, pos, buf_sz, " | Precision T5600 | F9:Theme");
    }

    buf[pos] = '\0';
    return pos;
}

EFI_STATUS __attribute__((ms_abi)) Hook_ReadKey(void *KeyData, uint32_t Timeout) {
    EFI_STATUS st = Orig_ReadKey(KeyData, Timeout);
    if (st == EFI_SUCCESS && KeyData) {
        const uint16_t *k = (const uint16_t *)KeyData;
        if (k[0] == 0x0013U && k[1] == 0x0000U) {
            gTheme ^= 1U;
            gThemeInitialized = 1U;

            T5600_EFI_RUNTIME_SERVICES *rt = sym_gRT;
            if (rt && rt->SetVariable) {
                uint8_t val = gTheme ? 1U : 0U;
                rt->SetVariable(
                    gVarThemeName,
                    &gT5600Guid,
                    EFI_VARIABLE_NON_VOLATILE | EFI_VARIABLE_BOOTSERVICE_ACCESS | EFI_VARIABLE_RUNTIME_ACCESS,
                    1ULL,
                    &val
                );
            }

            apply_palette();

            void *scr = sym_gMpScreen;
            void *target = sym_gMpPresentation ? sym_gMpPresentation : sym_gMainWindow;
            if (scr && target) {
                Orig_Invalidate(scr, (const uint8_t *)target + 0x18U);
                void **vtbl = *(void ***)target;
                if (vtbl && vtbl[2]) {
                    typedef void (__attribute__((ms_abi)) *draw_fn)(void *);
                    ((draw_fn)vtbl[2])(target);
                }
            }
            return EFI_NOT_READY;
        }
    }
    return st;
}
