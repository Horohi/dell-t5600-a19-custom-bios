#include "t5600_shared.h"

#define EFI_SUCCESS          0ULL
#define EFI_NOT_FOUND        0x800000000000000EULL
#define EVT_NOTIFY_SIGNAL    0x00000200U
#define TPL_CALLBACK         8ULL
#define T5600_NV_BS_RT \
    (EFI_VARIABLE_NON_VOLATILE | EFI_VARIABLE_BOOTSERVICE_ACCESS | EFI_VARIABLE_RUNTIME_ACCESS)
#define ACPI_PM_TIMER_PORT   0x0408U
#define ACPI_PM_MASK         0x00FFFFFFU
/* ~5.000 ms in 3,579,545 Hz ACPI PM timer ticks */
#define PM_CAL_TARGET_TICKS  17898U
#define PM_HZ                3579545ULL

static const T5600_EFI_GUID gT5600Guid = T5600_CUSTOM_GUID_INIT;

static const T5600_EFI_GUID gPciRootBridgeIoGuid =
    { 0x2F707EBB, 0x4A1A, 0x11D4, { 0x9A, 0x38, 0x00, 0x90, 0x27, 0x3F, 0xC1, 0x4D } };
static const T5600_EFI_GUID gGopAptioGuid =
    { 0x9042A9DE, 0x23DC, 0x4A38, { 0x96, 0xFB, 0x7A, 0xDE, 0xD0, 0x80, 0x51, 0x6A } };
static const T5600_EFI_GUID gGopSpecGuid =
    { 0x9042A9DE, 0x23DC, 0x4A38, { 0x96, 0xFB, 0x7A, 0xD0, 0x80, 0xF1, 0x6A, 0x2D } };
static const T5600_EFI_GUID gBlockIoGuid =
    { 0x964E5B21, 0x6459, 0x11D2, { 0x8E, 0x39, 0x00, 0xA0, 0xC9, 0x69, 0x72, 0x3B } };
static const T5600_EFI_GUID gLegacyBiosGuid =
    { 0xDB9A1E3D, 0x45CB, 0x4ABB, { 0x85, 0x3B, 0xE5, 0x38, 0x7F, 0xDB, 0x2E, 0x2D } };
static const T5600_EFI_GUID gVariableWriteArchGuid =
    { 0x6441F818, 0x6362, 0x4E44, { 0xB5, 0x70, 0x7D, 0xBA, 0x31, 0xDD, 0x24, 0x53 } };
static const T5600_EFI_GUID gReadyToBootGuid =
    { 0x7CE88FB3, 0x4BD7, 0x4679, { 0x87, 0xA8, 0xA8, 0xD8, 0xDE, 0xE5, 0x0D, 0x2B } };

/* Tail-profiling protocol / event-group GUIDs */
static const T5600_EFI_GUID gConOutStartedGuid =
    { 0xEF9A3971, 0xC1A0, 0x4A93, { 0xBD, 0x40, 0x5A, 0xA1, 0x65, 0xF2, 0xDC, 0x3A } };
static const T5600_EFI_GUID gConInStartedGuid =
    { 0x2DF1E051, 0x906D, 0x4EFF, { 0x86, 0x9D, 0x24, 0xE6, 0x53, 0x78, 0xFB, 0x9E } };
static const T5600_EFI_GUID gBbsMgrGuid =
    { 0x04484E87, 0xD0EA, 0x4F15, { 0xA5, 0x66, 0xB2, 0x96, 0xB0, 0xE3, 0x8E, 0xCB } };
static const T5600_EFI_GUID gAmtWrapperGuid =
    { 0xD54F49F6, 0x0DD4, 0x4276, { 0xB0, 0x9C, 0xDF, 0xE1, 0xFD, 0x80, 0x85, 0xF0 } };
static const T5600_EFI_GUID gConsoleCtrlGuid =
    { 0xF42F7782, 0x012E, 0x4C12, { 0x99, 0x56, 0x49, 0xF9, 0x43, 0x04, 0xF7, 0x21 } };
static const T5600_EFI_GUID gSmbiosGuid =
    { 0x5E90A50D, 0x6955, 0x4A49, { 0x90, 0x32, 0xDA, 0x38, 0x12, 0xF8, 0xE8, 0xE5 } };
static const T5600_EFI_GUID gUsbIoGuid =
    { 0x2B2F68D6, 0x0CD2, 0x44CF, { 0x8E, 0x8B, 0xBB, 0xA2, 0x0B, 0x1B, 0x5B, 0x75 } };
static const T5600_EFI_GUID gSimplePointerGuid =
    { 0x31878C87, 0x0B75, 0x11D5, { 0x9A, 0x4F, 0x00, 0x90, 0x27, 0x3F, 0xC1, 0x4D } };
static const T5600_EFI_GUID gFsGuid =
    { 0x964E5B22, 0x6459, 0x11D2, { 0x8E, 0x39, 0x00, 0xA0, 0xC9, 0x69, 0x72, 0x3B } };
static const T5600_EFI_GUID gBdsConnectDoneGuid =
    { 0xEF3E6FC2, 0x24A7, 0x4470, { 0xAF, 0xF4, 0x91, 0x66, 0x34, 0x4C, 0x16, 0x2E } };
static const T5600_EFI_GUID gBdsBeforeTseGuid =
    { 0xDBC9FD21, 0xFAD8, 0x45B0, { 0x9E, 0x78, 0x27, 0x15, 0x88, 0x67, 0xCC, 0x93 } };

/* Profiler protocol GUIDs */
static const T5600_EFI_GUID gDriverBindingGuid =
    { 0x18A031AB, 0xB443, 0x4D1A, { 0xA5, 0xC0, 0x0C, 0x09, 0x26, 0x1E, 0x9F, 0x71 } };
static const T5600_EFI_GUID gLoadedImageGuid =
    { 0x5B1B31A1, 0x9562, 0x11D2, { 0x8E, 0x3F, 0x00, 0xA0, 0xC9, 0x69, 0x72, 0x3B } };
static const T5600_EFI_GUID gPciIoGuid =
    { 0x4CF5B200, 0x68B8, 0x4CA5, { 0x9E, 0xEC, 0xB2, 0x3E, 0x3F, 0x50, 0x02, 0x9A } };

static const uint16_t gVarTimingsName[]    = u"T5600PostTimings";
static const uint16_t gVarTimerModeName[]  = u"T5600TimerMode";
static const uint16_t gVarBlockIoLogName[] = u"T5600BlockIoLog";
static const uint16_t gVarTailLogName[]    = u"T5600TailLog";
static const uint16_t gVarProfModeName[]   = u"T5600ProfMode";
static const uint16_t gVarSlowLogName[]    = u"T5600SlowLog";

static T5600_EFI_BOOT_SERVICES *gBS = 0;
static T5600_EFI_RUNTIME_SERVICES *gRT = 0;

static uint64_t gTscDxeStart = 0;
static uint64_t gTscPci = 0;
static uint64_t gTscVideo = 0;
static uint64_t gTscStorageFirst = 0;
static uint64_t gTscStorageLast = 0;
static uint64_t gTscCsm = 0;
static uint64_t gTscReadyToBoot = 0;
static uint32_t gBlockIoCount = 0;
static uint32_t gBlockIoLogged = 0;
static uint64_t gBlockIoTsc[T5600_BLOCKIO_MAX];

static uint64_t gTscConOutStarted = 0;
static uint64_t gTscConInStarted = 0;
static uint64_t gTscBbsMgr = 0;
static uint64_t gTscAmtWrapper = 0;
static uint64_t gTscConsoleCtrl = 0;
static uint64_t gTscSmbios = 0;
static uint64_t gTscUsbIoFirst = 0;
static uint64_t gTscUsbIoLast = 0;
static uint32_t gUsbIoCount = 0;
static uint32_t gUsbIoLogged = 0;
static uint64_t gUsbIoTsc[T5600_TAIL_MAX_USB];
static uint64_t gTscSimplePointer = 0;
static uint64_t gTscFsFirst = 0;
static uint64_t gTscFsLast = 0;
static uint32_t gFsCount = 0;
static uint64_t gTscBdsConnectDone = 0;
static uint64_t gTscBdsBeforeTse = 0;

static uint8_t  gReadyToBootSeen = 0;
static uint8_t  gPmCalibrated = 0;
static uint32_t gTscPerMs = 0;
static uint8_t  gTimerChecked = 0;
static uint8_t  gTimerEnabled = 0;
static uint8_t  gVarWriteReady = 0;

static void *gRegPci = 0;
static void *gRegGopAptio = 0;
static void *gRegGopSpec = 0;
static void *gRegBlockIo = 0;
static void *gRegLegacyBios = 0;
static void *gRegVarWrite = 0;
static void *gRegConOutStarted = 0;
static void *gRegConInStarted = 0;
static void *gRegBbsMgr = 0;
static void *gRegAmtWrapper = 0;
static void *gRegConsoleCtrl = 0;
static void *gRegSmbios = 0;
static void *gRegUsbIo = 0;
static void *gRegSimplePointer = 0;
static void *gRegFs = 0;
static void *gRegBdsBeforeTse = 0;

static T5600_POST_TIMINGS gData;
static T5600_BLOCKIO_LOG  gBlockIoLog;
static T5600_TAIL_LOG     gTailLog;

#define T5600_MAX_DB_HOOKS 96U

typedef struct {
    T5600_EFI_DRIVER_BINDING_PROTOCOL *Db;
    T5600_DRIVER_BINDING_SUPPORTED     OrigSupported;
    T5600_DRIVER_BINDING_START         OrigStart;
    T5600_EFI_GUID                     ImageGuid;
} T5600_DB_HOOK;

typedef struct {
    uint64_t       StartTsc;
    uint64_t       DurTsc;
    uint8_t        Kind;
    uint8_t        Depth;
    uint8_t        PciBus;
    uint8_t        PciDev;
    uint8_t        PciFunc;
    uint8_t        PciBaseClass;
    uint8_t        PciSubClass;
    uint8_t        PciProgIf;
    uint16_t       PciVid;
    uint16_t       PciDid;
    uint32_t       StatusLow;
    T5600_EFI_GUID DriverGuid;
} T5600_SLOW_RAW;

typedef struct {
    uint8_t  Bus;
    uint8_t  Dev;
    uint8_t  Func;
    uint8_t  BaseClass;
    uint8_t  SubClass;
    uint8_t  ProgIf;
    uint16_t Vid;
    uint16_t Did;
} T5600_PCI_INFO;

static T5600_DB_HOOK  gDbHooks[T5600_MAX_DB_HOOKS];
static uint32_t       gDbHookCount = 0;
static T5600_SLOW_RAW gSlowRaw[T5600_SLOW_MAX];
static uint32_t       gSlowCount = 0;
static uint32_t       gTotalSlow = 0;
static uint32_t       gTotalStartCalls = 0;
static uint32_t       gTotalConnCalls = 0;
static uint8_t        gProfDepth = 0;
static uint8_t        gProfChecked = 0;
static uint8_t        gProfEnabled = 0;
static uint8_t        gConnHooked = 0;
static T5600_SLOW_LOG gSlowLog;
static T5600_CONNECT_CONTROLLER gOrigConnectController = 0;

static inline uint32_t io_inl(uint16_t port) {
    uint32_t val;
    __asm__ volatile ("inl %1, %0" : "=a"(val) : "Nd"(port));
    return val;
}

static inline uint64_t read_msr(uint32_t msr) {
    uint32_t lo, hi;
    __asm__ volatile ("rdmsr" : "=a"(lo), "=d"(hi) : "c"(msr));
    return ((uint64_t)hi << 32) | lo;
}

static void zero_bytes(void *dst, uint64_t len) {
    volatile uint8_t *p = (volatile uint8_t *)dst;
    for (uint64_t i = 0; i < len; ++i) {
        p[i] = 0;
    }
}

static void copy_bytes(void *dst, const void *src_ptr, uint64_t len) {
    volatile uint8_t *d = (volatile uint8_t *)dst;
    const volatile uint8_t *s = (const volatile uint8_t *)src_ptr;
    for (uint64_t i = 0; i < len; ++i) {
        d[i] = s[i];
    }
}

static uint32_t try_calibrate_pm_timer(void) {
    uint32_t pm0 = io_inl(ACPI_PM_TIMER_PORT);
    if (pm0 == 0xFFFFFFFFU) {
        return 0;
    }
    pm0 &= ACPI_PM_MASK;

    /* Quick tick probe (~200 inl reads max -> <200 us if timer stopped) */
    int ticking = 0;
    for (uint32_t i = 0; i < 200U; ++i) {
        uint32_t cur = io_inl(ACPI_PM_TIMER_PORT);
        if (cur == 0xFFFFFFFFU) {
            return 0;
        }
        if ((cur & ACPI_PM_MASK) != pm0) {
            ticking = 1;
            break;
        }
    }
    if (!ticking) {
        return 0;
    }

    uint32_t start_pm = io_inl(ACPI_PM_TIMER_PORT) & ACPI_PM_MASK;
    uint64_t start_tsc = t5600_rdtsc();
    uint32_t dpm = 0;

    for (uint32_t iter = 0; iter < 200000U; ++iter) {
        uint32_t now_pm = io_inl(ACPI_PM_TIMER_PORT);
        if (now_pm == 0xFFFFFFFFU) {
            return 0;
        }
        dpm = (now_pm - start_pm) & ACPI_PM_MASK;
        if (dpm >= PM_CAL_TARGET_TICKS) {
            uint64_t dtsc = t5600_rdtsc() - start_tsc;
            if (dtsc == 0) {
                return 0;
            }
            uint64_t rate = (dtsc * PM_HZ) / ((uint64_t)dpm * 1000ULL);
            if (rate >= 500000ULL && rate <= 8000000ULL) {
                return (uint32_t)rate;
            }
            return 0;
        }
        if ((t5600_rdtsc() - start_tsc) > 100000000ULL) {
            break;
        }
    }
    return 0;
}

static uint32_t fallback_msr_ce_tsc_per_ms(void) {
    uint64_t plat_info = read_msr(0xCEU);
    uint32_t ratio = (uint32_t)((plat_info >> 8) & 0xFFU);
    if (ratio >= 8U && ratio <= 60U) {
        return ratio * 100000U;
    }
    return 2000000U;
}

static uint32_t tsc_to_ms(uint64_t tsc, uint32_t tsc_per_ms) {
    if (tsc == 0 || tsc_per_ms == 0) {
        return 0;
    }
    uint64_t ms = tsc / (uint64_t)tsc_per_ms;
    return (ms > 0xFFFFFFFFULL) ? 0xFFFFFFFFU : (uint32_t)ms;
}

static uint32_t append_str(char *buf, uint32_t pos, uint32_t cap, const char *s) {
    while (*s && pos + 1U < cap) {
        buf[pos++] = *s++;
    }
    return pos;
}

static uint32_t append_tenths_s(char *buf, uint32_t pos, uint32_t cap, uint32_t ms) {
    uint32_t tenths = (ms + 50U) / 100U;
    uint32_t whole = tenths / 10U;
    uint32_t frac = tenths % 10U;
    char tmp[16];
    uint32_t n = 0;

    if (whole == 0) {
        tmp[n++] = '0';
    } else {
        while (whole > 0 && n < sizeof(tmp)) {
            tmp[n++] = (char)('0' + (whole % 10U));
            whole /= 10U;
        }
    }
    while (n > 0 && pos + 1U < cap) {
        buf[pos++] = tmp[--n];
    }
    if (pos + 2U < cap) {
        buf[pos++] = '.';
        buf[pos++] = (char)('0' + frac);
    }
    return pos;
}

static void publish_timings(void) {
    if (!gPmCalibrated) {
        uint32_t pm_rate = try_calibrate_pm_timer();
        if (pm_rate != 0) {
            gTscPerMs = pm_rate;
            gPmCalibrated = 1;
        }
    }

    uint16_t flags = 0;
    uint32_t rate = gTscPerMs;
    if (gPmCalibrated && rate != 0) {
        flags |= T5600_FLAG_PM_TIMER_CAL;
    } else {
        rate = fallback_msr_ce_tsc_per_ms();
        flags |= T5600_FLAG_MSR_CE_CAL;
    }
    if (gReadyToBootSeen) {
        flags |= T5600_FLAG_READY_TO_BOOT;
    }

    zero_bytes(&gData, sizeof(gData));
    gData.Magic          = T5600_POST_MAGIC;
    gData.Version        = T5600_POST_VERSION;
    gData.TscPerMs       = rate;
    gData.PeiMs          = tsc_to_ms(gTscDxeStart, rate);
    gData.PciMs          = tsc_to_ms(gTscPci, rate);
    gData.VideoMs        = tsc_to_ms(gTscVideo, rate);
    gData.StorageFirstMs = tsc_to_ms(gTscStorageFirst, rate);
    gData.StorageLastMs  = tsc_to_ms(gTscStorageLast, rate);
    gData.CsmMs          = tsc_to_ms(gTscCsm, rate);
    gData.ReadyToBootMs  = tsc_to_ms(gTscReadyToBoot, rate);
    gData.BlockIoCount   = gBlockIoCount;
    gData.TscDxeStart    = gTscDxeStart;
    gData.TscLastUpdate  = t5600_rdtsc();

    uint32_t pos = 0;
    const uint32_t cap = sizeof(gData.Summary);
    pos = append_str(gData.Summary, pos, cap, "PEI:");
    pos = append_tenths_s(gData.Summary, pos, cap, gData.PeiMs);
    if (gData.PciMs) {
        pos = append_str(gData.Summary, pos, cap, " PCI@");
        pos = append_tenths_s(gData.Summary, pos, cap, gData.PciMs);
    }
    if (gData.VideoMs) {
        pos = append_str(gData.Summary, pos, cap, " VID@");
        pos = append_tenths_s(gData.Summary, pos, cap, gData.VideoMs);
    }
    if (gData.StorageLastMs) {
        pos = append_str(gData.Summary, pos, cap, " STO@");
        pos = append_tenths_s(gData.Summary, pos, cap, gData.StorageLastMs);
    }
    if (gData.ReadyToBootMs) {
        pos = append_str(gData.Summary, pos, cap, " TOT:");
        pos = append_tenths_s(gData.Summary, pos, cap, gData.ReadyToBootMs);
    }
    if (pos + 1U < cap) {
        gData.Summary[pos++] = 's';
    }
    gData.Summary[pos] = '\0';

    if (gRT && gRT->SetVariable) {
        flags |= T5600_FLAG_VAR_WRITTEN;
        gData.Flags = flags;
        EFI_STATUS st = gRT->SetVariable(
            gVarTimingsName,
            &gT5600Guid,
            EFI_VARIABLE_BOOTSERVICE_ACCESS | EFI_VARIABLE_RUNTIME_ACCESS,
            sizeof(gData),
            &gData
        );
        if (st != EFI_SUCCESS) {
            gData.Flags &= (uint16_t)(~T5600_FLAG_VAR_WRITTEN);
        }

        if (gBlockIoCount > 0U) {
            zero_bytes(&gBlockIoLog, sizeof(gBlockIoLog));
            gBlockIoLog.Magic = T5600_BLOCKIO_MAGIC;
            gBlockIoLog.Version = 1U;
            uint32_t n = (gBlockIoLogged <= T5600_BLOCKIO_MAX) ? gBlockIoLogged : T5600_BLOCKIO_MAX;
            gBlockIoLog.Count = (uint16_t)n;
            gBlockIoLog.TotalCount = gBlockIoCount;
            gBlockIoLog.TscPerMs = rate;
            for (uint32_t i = 0; i < n; ++i) {
                gBlockIoLog.EntryMs[i] = tsc_to_ms(gBlockIoTsc[i], rate);
            }
            gRT->SetVariable(
                gVarBlockIoLogName,
                &gT5600Guid,
                EFI_VARIABLE_BOOTSERVICE_ACCESS | EFI_VARIABLE_RUNTIME_ACCESS,
                sizeof(gBlockIoLog),
                &gBlockIoLog
            );
        }

        zero_bytes(&gTailLog, sizeof(gTailLog));
        gTailLog.Magic            = T5600_TAIL_MAGIC;
        gTailLog.Version          = T5600_TAIL_VERSION;
        uint32_t un = (gUsbIoLogged <= T5600_TAIL_MAX_USB) ? gUsbIoLogged : T5600_TAIL_MAX_USB;
        gTailLog.UsbLogged        = (uint16_t)un;
        gTailLog.TscPerMs         = rate;
        gTailLog.ConOutStartedMs  = tsc_to_ms(gTscConOutStarted, rate);
        gTailLog.ConInStartedMs   = tsc_to_ms(gTscConInStarted, rate);
        gTailLog.BbsMgrMs         = tsc_to_ms(gTscBbsMgr, rate);
        gTailLog.AmtWrapperMs     = tsc_to_ms(gTscAmtWrapper, rate);
        gTailLog.ConsoleCtrlMs    = tsc_to_ms(gTscConsoleCtrl, rate);
        gTailLog.SmbiosMs         = tsc_to_ms(gTscSmbios, rate);
        gTailLog.UsbIoFirstMs     = tsc_to_ms(gTscUsbIoFirst, rate);
        gTailLog.UsbIoLastMs      = tsc_to_ms(gTscUsbIoLast, rate);
        gTailLog.UsbIoCount       = gUsbIoCount;
        gTailLog.SimplePointerMs  = tsc_to_ms(gTscSimplePointer, rate);
        gTailLog.FsFirstMs        = tsc_to_ms(gTscFsFirst, rate);
        gTailLog.FsLastMs         = tsc_to_ms(gTscFsLast, rate);
        gTailLog.FsCount          = gFsCount;
        gTailLog.BdsConnectDoneMs = tsc_to_ms(gTscBdsConnectDone, rate);
        gTailLog.BdsBeforeTseMs   = tsc_to_ms(gTscBdsBeforeTse, rate);
        for (uint32_t i = 0; i < un; ++i) {
            gTailLog.UsbEntryMs[i] = tsc_to_ms(gUsbIoTsc[i], rate);
        }
        gRT->SetVariable(
            gVarTailLogName,
            &gT5600Guid,
            EFI_VARIABLE_BOOTSERVICE_ACCESS | EFI_VARIABLE_RUNTIME_ACCESS,
            sizeof(gTailLog),
            &gTailLog
        );

        if (gTotalStartCalls > 0U || gTotalConnCalls > 0U || gSlowCount > 0U || gDbHookCount > 0U) {
            zero_bytes(&gSlowLog, sizeof(gSlowLog));
            gSlowLog.Magic           = T5600_SLOW_MAGIC;
            gSlowLog.Version         = T5600_SLOW_VERSION;
            uint32_t sn = (gSlowCount <= T5600_SLOW_MAX) ? gSlowCount : T5600_SLOW_MAX;
            gSlowLog.Count           = (uint16_t)sn;
            gSlowLog.TotalSlow       = gTotalSlow;
            gSlowLog.HookedDrivers   = gDbHookCount;
            gSlowLog.TotalStartCalls = gTotalStartCalls;
            gSlowLog.TotalConnCalls  = gTotalConnCalls;
            gSlowLog.TscPerMs        = rate;
            for (uint32_t i = 0; i < sn; ++i) {
                gSlowLog.Entries[i].StartMs      = tsc_to_ms(gSlowRaw[i].StartTsc, rate);
                gSlowLog.Entries[i].DurationMs   = tsc_to_ms(gSlowRaw[i].DurTsc, rate);
                gSlowLog.Entries[i].Kind         = gSlowRaw[i].Kind;
                gSlowLog.Entries[i].Depth        = gSlowRaw[i].Depth;
                gSlowLog.Entries[i].PciBus       = gSlowRaw[i].PciBus;
                gSlowLog.Entries[i].PciDev       = gSlowRaw[i].PciDev;
                gSlowLog.Entries[i].PciFunc      = gSlowRaw[i].PciFunc;
                gSlowLog.Entries[i].PciBaseClass = gSlowRaw[i].PciBaseClass;
                gSlowLog.Entries[i].PciSubClass  = gSlowRaw[i].PciSubClass;
                gSlowLog.Entries[i].PciProgIf    = gSlowRaw[i].PciProgIf;
                gSlowLog.Entries[i].PciVid       = gSlowRaw[i].PciVid;
                gSlowLog.Entries[i].PciDid       = gSlowRaw[i].PciDid;
                gSlowLog.Entries[i].StatusLow    = gSlowRaw[i].StatusLow;
                copy_bytes(&gSlowLog.Entries[i].DriverGuid, &gSlowRaw[i].DriverGuid, sizeof(T5600_EFI_GUID));
            }
            gRT->SetVariable(
                gVarSlowLogName,
                &gT5600Guid,
                EFI_VARIABLE_BOOTSERVICE_ACCESS | EFI_VARIABLE_RUNTIME_ACCESS,
                sizeof(gSlowLog),
                &gSlowLog
            );
        }
    } else {
        gData.Flags = flags;
    }
}

static void update_bs_crc32(void) {
    if (gBS && gBS->CalculateCrc32) {
        gBS->Hdr.CRC32 = 0;
        gBS->CalculateCrc32(gBS, gBS->Hdr.HeaderSize, &gBS->Hdr.CRC32);
    }
}

static void extract_ffs_guid(EFI_HANDLE image_handle, T5600_EFI_GUID *out) {
    zero_bytes(out, sizeof(T5600_EFI_GUID));
    if (!image_handle || !gBS || !gBS->HandleProtocol) {
        return;
    }
    T5600_EFI_LOADED_IMAGE_PROTOCOL *li = 0;
    if (gBS->HandleProtocol(image_handle, &gLoadedImageGuid, (void **)&li) != EFI_SUCCESS || !li || !li->FilePath) {
        return;
    }
    const uint8_t *p = (const uint8_t *)li->FilePath;
    for (uint32_t i = 0; i < 8U; ++i) {
        const T5600_EFI_DEVICE_PATH_HEADER *hdr = (const T5600_EFI_DEVICE_PATH_HEADER *)p;
        if (hdr->Type == 0x7FU || hdr->Length < 4U) {
            break;
        }
        if (hdr->Type == 4U && hdr->SubType == 6U && hdr->Length >= 20U) {
            copy_bytes(out, p + 4U, sizeof(T5600_EFI_GUID));
            return;
        }
        p += hdr->Length;
    }
}

static void read_pci_info(EFI_HANDLE ctrl, T5600_PCI_INFO *info) {
    info->Bus       = 0xFFU;
    info->Dev       = 0xFFU;
    info->Func      = 0xFFU;
    info->BaseClass = 0xFFU;
    info->SubClass  = 0xFFU;
    info->ProgIf    = 0xFFU;
    info->Vid       = 0xFFFFU;
    info->Did       = 0xFFFFU;

    if (!ctrl || !gBS || !gBS->HandleProtocol) {
        return;
    }
    T5600_EFI_PCI_IO_PROTOCOL *pci = 0;
    if (gBS->HandleProtocol(ctrl, &gPciIoGuid, (void **)&pci) != EFI_SUCCESS || !pci) {
        return;
    }
    if (pci->GetLocation) {
        uint64_t seg = 0, bus = 0, dev = 0, func = 0;
        if (pci->GetLocation(pci, &seg, &bus, &dev, &func) == EFI_SUCCESS) {
            info->Bus  = (uint8_t)(bus & 0xFFU);
            info->Dev  = (uint8_t)(dev & 0xFFU);
            info->Func = (uint8_t)(func & 0xFFU);
        }
    }
    if (pci->PciRead) {
        uint32_t viddid = 0xFFFFFFFFU;
        uint32_t clsrev = 0xFFFFFFFFU;
        if (pci->PciRead(pci, 2U, 0x00U, 1ULL, &viddid) == EFI_SUCCESS) {
            info->Vid = (uint16_t)(viddid & 0xFFFFU);
            info->Did = (uint16_t)((viddid >> 16) & 0xFFFFU);
        }
        if (pci->PciRead(pci, 2U, 0x08U, 1ULL, &clsrev) == EFI_SUCCESS) {
            info->ProgIf    = (uint8_t)((clsrev >> 8) & 0xFFU);
            info->SubClass  = (uint8_t)((clsrev >> 16) & 0xFFU);
            info->BaseClass = (uint8_t)((clsrev >> 24) & 0xFFU);
        }
    }
}

static uint64_t slow_thresh_tsc(void) {
    uint32_t approx_rate = gTscPerMs ? gTscPerMs : fallback_msr_ce_tsc_per_ms();
    return (uint64_t)T5600_SLOW_THRESH_MS * (uint64_t)approx_rate;
}

static void record_slow_call(
    uint8_t               kind,
    uint8_t               depth,
    uint64_t              start_tsc,
    uint64_t              dur_tsc,
    const T5600_PCI_INFO *pci,
    EFI_STATUS            st,
    const T5600_EFI_GUID *drv_guid
) {
    if (dur_tsc < slow_thresh_tsc()) {
        return;
    }
    gTotalSlow++;
    if (gSlowCount < T5600_SLOW_MAX) {
        T5600_SLOW_RAW *e = &gSlowRaw[gSlowCount++];
        e->StartTsc     = start_tsc;
        e->DurTsc       = dur_tsc;
        e->Kind         = kind;
        e->Depth        = depth;
        e->PciBus       = pci->Bus;
        e->PciDev       = pci->Dev;
        e->PciFunc      = pci->Func;
        e->PciBaseClass = pci->BaseClass;
        e->PciSubClass  = pci->SubClass;
        e->PciProgIf    = pci->ProgIf;
        e->PciVid       = pci->Vid;
        e->PciDid       = pci->Did;
        e->StatusLow    = (uint32_t)(st & 0xFFFFFFFFULL);
        if (drv_guid) {
            copy_bytes(&e->DriverGuid, drv_guid, sizeof(T5600_EFI_GUID));
        } else {
            zero_bytes(&e->DriverGuid, sizeof(T5600_EFI_GUID));
        }
    }
}

static T5600_DB_HOOK *find_db_hook(T5600_EFI_DRIVER_BINDING_PROTOCOL *db) {
    for (uint32_t i = 0; i < gDbHookCount; ++i) {
        if (gDbHooks[i].Db == db) {
            return &gDbHooks[i];
        }
    }
    return 0;
}

static EFI_STATUS __attribute__((ms_abi)) hooked_db_supported(
    T5600_EFI_DRIVER_BINDING_PROTOCOL *This,
    EFI_HANDLE                         ControllerHandle,
    void                              *RemainingDevicePath
) {
    T5600_DB_HOOK *h = find_db_hook(This);
    if (!h || !h->OrigSupported) {
        return EFI_NOT_FOUND;
    }
    uint8_t depth = gProfDepth;
    gProfDepth = (uint8_t)(depth + 1U);
    uint64_t t0 = t5600_rdtsc();
    EFI_STATUS st = h->OrigSupported(This, ControllerHandle, RemainingDevicePath);
    uint64_t t1 = t5600_rdtsc();
    gProfDepth = depth;

    if (t1 > t0) {
        uint64_t dur = t1 - t0;
        if (dur >= slow_thresh_tsc()) {
            T5600_PCI_INFO pci;
            read_pci_info(ControllerHandle, &pci);
            record_slow_call(T5600_KIND_DB_SUPP, depth, t0, dur, &pci, st, &h->ImageGuid);
        }
    }
    return st;
}

static EFI_STATUS __attribute__((ms_abi)) hooked_db_start(
    T5600_EFI_DRIVER_BINDING_PROTOCOL *This,
    EFI_HANDLE                         ControllerHandle,
    void                              *RemainingDevicePath
) {
    T5600_DB_HOOK *h = find_db_hook(This);
    if (!h || !h->OrigStart) {
        return EFI_NOT_FOUND;
    }
    gTotalStartCalls++;
    T5600_PCI_INFO pci;
    read_pci_info(ControllerHandle, &pci);

    uint8_t depth = gProfDepth;
    gProfDepth = (uint8_t)(depth + 1U);
    uint64_t t0 = t5600_rdtsc();
    EFI_STATUS st = h->OrigStart(This, ControllerHandle, RemainingDevicePath);
    uint64_t t1 = t5600_rdtsc();
    gProfDepth = depth;

    if (t1 > t0) {
        record_slow_call(T5600_KIND_DB_START, depth, t0, t1 - t0, &pci, st, &h->ImageGuid);
    }
    return st;
}

static void scan_and_hook_driver_bindings(void) {
    if (!gBS || !gBS->LocateHandleBuffer || !gBS->HandleProtocol) {
        return;
    }
    uint64_t count = 0;
    EFI_HANDLE *handles = 0;
    EFI_STATUS st = gBS->LocateHandleBuffer(2U, &gDriverBindingGuid, 0, &count, &handles);
    if (st != EFI_SUCCESS || !handles) {
        return;
    }
    for (uint64_t i = 0; i < count; ++i) {
        if (gDbHookCount >= T5600_MAX_DB_HOOKS) {
            break;
        }
        T5600_EFI_DRIVER_BINDING_PROTOCOL *db = 0;
        if (gBS->HandleProtocol(handles[i], &gDriverBindingGuid, (void **)&db) != EFI_SUCCESS || !db) {
            continue;
        }
        if (!db->Supported || !db->Start) {
            continue;
        }
        if (db->Supported == hooked_db_supported || find_db_hook(db) != 0) {
            continue;
        }
        T5600_DB_HOOK *slot = &gDbHooks[gDbHookCount++];
        slot->Db            = db;
        slot->OrigSupported = db->Supported;
        slot->OrigStart     = db->Start;
        extract_ffs_guid(db->ImageHandle, &slot->ImageGuid);
        db->Supported = hooked_db_supported;
        db->Start     = hooked_db_start;
    }
    if (gBS->FreePool) {
        gBS->FreePool(handles);
    }
}

static EFI_STATUS __attribute__((ms_abi)) hooked_connect_controller(
    EFI_HANDLE  ControllerHandle,
    EFI_HANDLE *DriverImageHandle,
    void       *RemainingDevicePath,
    uint8_t     Recursive
) {
    if (!gOrigConnectController) {
        return EFI_NOT_FOUND;
    }
    gTotalConnCalls++;
    if (gProfEnabled && gProfDepth == 0U) {
        scan_and_hook_driver_bindings();
    }
    T5600_PCI_INFO pci;
    read_pci_info(ControllerHandle, &pci);

    uint8_t depth = gProfDepth;
    gProfDepth = (uint8_t)(depth + 1U);
    uint64_t t0 = t5600_rdtsc();
    EFI_STATUS st = gOrigConnectController(ControllerHandle, DriverImageHandle, RemainingDevicePath, Recursive);
    uint64_t t1 = t5600_rdtsc();
    gProfDepth = depth;

    if (t1 > t0) {
        record_slow_call(T5600_KIND_CONNECT, depth, t0, t1 - t0, &pci, st, 0);
    }
    return st;
}

static void unhook_profiler(void) {
    for (uint32_t i = 0; i < gDbHookCount; ++i) {
        if (gDbHooks[i].Db) {
            if (gDbHooks[i].OrigSupported) {
                gDbHooks[i].Db->Supported = gDbHooks[i].OrigSupported;
            }
            if (gDbHooks[i].OrigStart) {
                gDbHooks[i].Db->Start = gDbHooks[i].OrigStart;
            }
        }
    }
    if (gConnHooked && gBS && gOrigConnectController) {
        gBS->ConnectController = gOrigConnectController;
        update_bs_crc32();
    }
    gConnHooked = 0U;
    gProfEnabled = 0U;
}

static void check_prof_arm_once(void) {
    if (gProfChecked || !gRT || !gRT->GetVariable || !gRT->SetVariable) {
        return;
    }
    uint32_t attr = 0;
    uint64_t sz = sizeof(uint8_t);
    uint8_t mode = 0;
    EFI_STATUS st = gRT->GetVariable(gVarProfModeName, &gT5600Guid, &attr, &sz, &mode);
    if (st == EFI_NOT_FOUND) {
        gProfChecked = 1U;
        gProfEnabled = 0U;
        return;
    }
    if (st != EFI_SUCCESS) {
        gProfEnabled = 0U;
        if (gVarWriteReady) {
            gProfChecked = 1U;
        }
        return;
    }
    if (sz >= 1ULL) {
        gProfChecked = 1U;
        if (mode == 1U) {
            uint8_t zero = 0U;
            EFI_STATUS wst = gRT->SetVariable(
                gVarProfModeName,
                &gT5600Guid,
                attr ? attr : T5600_NV_BS_RT,
                sizeof(zero),
                &zero
            );
            if (wst == EFI_SUCCESS) {
                gProfEnabled = 1U;
                if (gBS && gBS->ConnectController && !gConnHooked) {
                    gOrigConnectController = gBS->ConnectController;
                    gBS->ConnectController = hooked_connect_controller;
                    update_bs_crc32();
                    gConnHooked = 1U;
                }
                scan_and_hook_driver_bindings();
            } else {
                gProfEnabled = 0U;
            }
        } else {
            gProfEnabled = 0U;
        }
    }
}

static void check_timer_arm_once(void) {
    if (gTimerChecked || !gRT || !gRT->GetVariable || !gRT->SetVariable) {
        return;
    }
    uint32_t attr = 0;
    uint64_t sz = sizeof(uint8_t);
    uint8_t mode = 0;
    EFI_STATUS st = gRT->GetVariable(gVarTimerModeName, &gT5600Guid, &attr, &sz, &mode);
    if (st == EFI_NOT_FOUND) {
        gTimerChecked = 1U;
        gTimerEnabled = 0U;
        return;
    }
    if (st != EFI_SUCCESS) {
        gTimerEnabled = 0U;
        if (gVarWriteReady) {
            gTimerChecked = 1U;
        }
        return;
    }
    if (sz >= 1ULL) {
        gTimerChecked = 1U;
        if (mode == 1U) {
            uint8_t zero = 0U;
            EFI_STATUS wst = gRT->SetVariable(
                gVarTimerModeName,
                &gT5600Guid,
                attr ? attr : T5600_NV_BS_RT,
                sizeof(zero),
                &zero
            );
            gTimerEnabled = (wst == EFI_SUCCESS) ? 1U : 0U;
        } else if (mode == 2U) {
            gTimerEnabled = 1U;
        } else {
            gTimerEnabled = 0U;
        }
    }
}

static void maybe_publish_timings(void) {
    if (!gTimerEnabled) {
        return;
    }
    publish_timings();
}

static void __attribute__((ms_abi)) on_pci(EFI_EVENT ev, void *ctx) {
    (void)ev; (void)ctx;
    if (gTscPci == 0) {
        gTscPci = t5600_rdtsc();
        maybe_publish_timings();
    }
}

static void __attribute__((ms_abi)) on_video(EFI_EVENT ev, void *ctx) {
    (void)ev; (void)ctx;
    if (gTscVideo == 0) {
        gTscVideo = t5600_rdtsc();
        maybe_publish_timings();
    }
}

static void __attribute__((ms_abi)) on_block_io(EFI_EVENT ev, void *ctx) {
    (void)ev; (void)ctx;
    uint64_t now = t5600_rdtsc();
    if (gTscStorageFirst == 0) {
        gTscStorageFirst = now;
    }
    gTscStorageLast = now;
    if (gBlockIoLogged < T5600_BLOCKIO_MAX) {
        gBlockIoTsc[gBlockIoLogged++] = now;
    }
    gBlockIoCount++;
    maybe_publish_timings();
}

static void __attribute__((ms_abi)) on_legacy_bios(EFI_EVENT ev, void *ctx) {
    (void)ev; (void)ctx;
    if (gTscCsm == 0) {
        gTscCsm = t5600_rdtsc();
        maybe_publish_timings();
    }
}

static void __attribute__((ms_abi)) on_con_out_started(EFI_EVENT ev, void *ctx) {
    (void)ev; (void)ctx;
    if (gTscConOutStarted == 0) {
        gTscConOutStarted = t5600_rdtsc();
        maybe_publish_timings();
    }
}

static void __attribute__((ms_abi)) on_con_in_started(EFI_EVENT ev, void *ctx) {
    (void)ev; (void)ctx;
    if (gTscConInStarted == 0) {
        gTscConInStarted = t5600_rdtsc();
        maybe_publish_timings();
    }
}

static void __attribute__((ms_abi)) on_bbs_mgr(EFI_EVENT ev, void *ctx) {
    (void)ev; (void)ctx;
    if (gTscBbsMgr == 0) {
        gTscBbsMgr = t5600_rdtsc();
        maybe_publish_timings();
    }
}

static void __attribute__((ms_abi)) on_amt_wrapper(EFI_EVENT ev, void *ctx) {
    (void)ev; (void)ctx;
    if (gTscAmtWrapper == 0) {
        gTscAmtWrapper = t5600_rdtsc();
        maybe_publish_timings();
    }
}

static void __attribute__((ms_abi)) on_console_ctrl(EFI_EVENT ev, void *ctx) {
    (void)ev; (void)ctx;
    if (gTscConsoleCtrl == 0) {
        gTscConsoleCtrl = t5600_rdtsc();
        maybe_publish_timings();
    }
}

static void __attribute__((ms_abi)) on_smbios(EFI_EVENT ev, void *ctx) {
    (void)ev; (void)ctx;
    if (gTscSmbios == 0) {
        gTscSmbios = t5600_rdtsc();
        maybe_publish_timings();
    }
}

static void __attribute__((ms_abi)) on_usb_io(EFI_EVENT ev, void *ctx) {
    (void)ev; (void)ctx;
    uint64_t now = t5600_rdtsc();
    if (gTscUsbIoFirst == 0) {
        gTscUsbIoFirst = now;
    }
    gTscUsbIoLast = now;
    if (gUsbIoLogged < T5600_TAIL_MAX_USB) {
        gUsbIoTsc[gUsbIoLogged++] = now;
    }
    gUsbIoCount++;
    maybe_publish_timings();
}

static void __attribute__((ms_abi)) on_simple_pointer(EFI_EVENT ev, void *ctx) {
    (void)ev; (void)ctx;
    if (gTscSimplePointer == 0) {
        gTscSimplePointer = t5600_rdtsc();
        maybe_publish_timings();
    }
}

static void __attribute__((ms_abi)) on_fs(EFI_EVENT ev, void *ctx) {
    (void)ev; (void)ctx;
    uint64_t now = t5600_rdtsc();
    if (gTscFsFirst == 0) {
        gTscFsFirst = now;
    }
    gTscFsLast = now;
    gFsCount++;
    maybe_publish_timings();
}

static void __attribute__((ms_abi)) on_bds_connect_done(EFI_EVENT ev, void *ctx) {
    (void)ev; (void)ctx;
    if (gTscBdsConnectDone == 0) {
        gTscBdsConnectDone = t5600_rdtsc();
        maybe_publish_timings();
    }
}

static void __attribute__((ms_abi)) on_bds_before_tse(EFI_EVENT ev, void *ctx) {
    (void)ev; (void)ctx;
    if (gTscBdsBeforeTse == 0) {
        gTscBdsBeforeTse = t5600_rdtsc();
        maybe_publish_timings();
    }
}

static void __attribute__((ms_abi)) on_var_write(EFI_EVENT ev, void *ctx) {
    (void)ev; (void)ctx;
    gVarWriteReady = 1U;
    check_timer_arm_once();
    check_prof_arm_once();
    maybe_publish_timings();
}

static void __attribute__((ms_abi)) on_ready_to_boot(EFI_EVENT ev, void *ctx) {
    (void)ev; (void)ctx;
    if (gTscReadyToBoot == 0) {
        gTscReadyToBoot = t5600_rdtsc();
    }
    unhook_profiler();
    gReadyToBootSeen = 1;
    if (!gTimerChecked) {
        check_timer_arm_once();
    }
    maybe_publish_timings();
}

static void reg_proto(const T5600_EFI_GUID *guid, T5600_EVENT_NOTIFY cb, void **reg) {
    if (!gBS || !gBS->CreateEvent || !gBS->RegisterProtocolNotify) {
        return;
    }
    EFI_EVENT evt = 0;
    if (gBS->CreateEvent(EVT_NOTIFY_SIGNAL, TPL_CALLBACK, cb, 0, &evt) == EFI_SUCCESS && evt != 0) {
        gBS->RegisterProtocolNotify(guid, evt, reg);
    }
}

EFI_STATUS __attribute__((ms_abi)) EfiMain(EFI_HANDLE ImageHandle, T5600_EFI_SYSTEM_TABLE *SystemTable) {
    (void)ImageHandle;
    gTscDxeStart = t5600_rdtsc();

    if (!SystemTable) {
        return EFI_SUCCESS;
    }
    gRT = SystemTable->RuntimeServices;
    gBS = SystemTable->BootServices;

    reg_proto(&gPciRootBridgeIoGuid, on_pci, &gRegPci);
    reg_proto(&gGopAptioGuid, on_video, &gRegGopAptio);
    reg_proto(&gGopSpecGuid, on_video, &gRegGopSpec);
    reg_proto(&gBlockIoGuid, on_block_io, &gRegBlockIo);
    reg_proto(&gLegacyBiosGuid, on_legacy_bios, &gRegLegacyBios);
    reg_proto(&gVariableWriteArchGuid, on_var_write, &gRegVarWrite);

    reg_proto(&gConOutStartedGuid, on_con_out_started, &gRegConOutStarted);
    reg_proto(&gConInStartedGuid, on_con_in_started, &gRegConInStarted);
    reg_proto(&gBbsMgrGuid, on_bbs_mgr, &gRegBbsMgr);
    reg_proto(&gAmtWrapperGuid, on_amt_wrapper, &gRegAmtWrapper);
    reg_proto(&gConsoleCtrlGuid, on_console_ctrl, &gRegConsoleCtrl);
    reg_proto(&gSmbiosGuid, on_smbios, &gRegSmbios);
    reg_proto(&gUsbIoGuid, on_usb_io, &gRegUsbIo);
    reg_proto(&gSimplePointerGuid, on_simple_pointer, &gRegSimplePointer);
    reg_proto(&gFsGuid, on_fs, &gRegFs);
    reg_proto(&gBdsBeforeTseGuid, on_bds_before_tse, &gRegBdsBeforeTse);

    if (gBS && gBS->Hdr.Revision >= 0x00020000U && gBS->Hdr.HeaderSize >= 0x178U && gBS->CreateEventEx) {
        EFI_EVENT rtb_evt = 0;
        gBS->CreateEventEx(EVT_NOTIFY_SIGNAL, TPL_CALLBACK, on_ready_to_boot, 0, &gReadyToBootGuid, &rtb_evt);
        EFI_EVENT bds_conn_evt = 0;
        gBS->CreateEventEx(EVT_NOTIFY_SIGNAL, TPL_CALLBACK, on_bds_connect_done, 0, &gBdsConnectDoneGuid, &bds_conn_evt);
    }

    return EFI_SUCCESS;
}
