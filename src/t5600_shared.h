#ifndef T5600_SHARED_H
#define T5600_SHARED_H

#include <stdint.h>

/* Vendor GUID: 54543536-2026-4139-A190-543536303020 */
#define T5600_CUSTOM_GUID_INIT \
    { 0x54543536U, 0x2026U, 0x4139U, { 0xA1, 0x90, 0x54, 0x35, 0x36, 0x30, 0x30, 0x20 } }

#define T5600_POST_MAGIC    0x50363554U /* 'T56P' LE */
#define T5600_POST_VERSION  1U
#define T5600_BLOCKIO_MAGIC 0x42363554U /* 'T56B' LE */
#define T5600_BLOCKIO_MAX   24U
#define T5600_TAIL_MAGIC    0x54363554U /* 'T56T' LE */
#define T5600_TAIL_VERSION  1U
#define T5600_TAIL_MAX_USB  16U

#define T5600_SLOW_MAGIC     0x53363554U /* 'T56S' LE */
#define T5600_SLOW_VERSION   1U
#define T5600_SLOW_MAX       48U
#define T5600_SLOW_THRESH_MS 15U
#define T5600_KIND_DB_START  1U
#define T5600_KIND_DB_SUPP   2U
#define T5600_KIND_CONNECT   3U

#define T5600_FLAG_PM_TIMER_CAL  (1U << 0)
#define T5600_FLAG_MSR_CE_CAL    (1U << 1)
#define T5600_FLAG_READY_TO_BOOT (1U << 2)
#define T5600_FLAG_VAR_WRITTEN   (1U << 3)

#define EFI_VARIABLE_NON_VOLATILE       0x00000001U
#define EFI_VARIABLE_BOOTSERVICE_ACCESS 0x00000002U
#define EFI_VARIABLE_RUNTIME_ACCESS     0x00000004U

typedef struct {
    uint32_t Data1;
    uint16_t Data2;
    uint16_t Data3;
    uint8_t  Data4[8];
} T5600_EFI_GUID;

typedef uint64_t EFI_STATUS;
typedef void    *EFI_HANDLE;
typedef void    *EFI_EVENT;
typedef uint64_t EFI_TPL;

#pragma pack(push, 1)
typedef struct {
    uint32_t Magic;          /* 0x50363554 ('T56P') */
    uint16_t Version;        /* 1 */
    uint16_t Flags;          /* bit0=PmTimerCal, bit1=MsrCeFallback, bit2=ReadyToBootSeen, bit3=VarWritten */
    uint32_t TscPerMs;       /* calibrated TSC ticks per ms */
    uint32_t PeiMs;          /* Reset(0) -> DXE entry (PEI + QPI + RAM MRC) */
    uint32_t PciMs;          /* Reset(0) -> first PciRootBridgeIo */
    uint32_t VideoMs;        /* Reset(0) -> first GraphicsOutput */
    uint32_t StorageFirstMs; /* Reset(0) -> first BlockIo */
    uint32_t StorageLastMs;  /* Reset(0) -> last BlockIo */
    uint32_t CsmMs;          /* Reset(0) -> first LegacyBios */
    uint32_t ReadyToBootMs;  /* Reset(0) -> ReadyToBoot (0 until OS boot) */
    uint32_t BlockIoCount;   /* count of BlockIo protocol callbacks */
    uint32_t Reserved0;      /* align to 128 bytes */
    uint64_t TscDxeStart;    /* raw TSC captured at EfiMain entry */
    uint64_t TscLastUpdate;  /* raw TSC at last PublishTimings() */
    char     Summary[64];    /* NUL-terminated ASCII summary */
} T5600_POST_TIMINGS;
#pragma pack(pop)

_Static_assert(sizeof(T5600_POST_TIMINGS) == 128, "T5600_POST_TIMINGS must be 128 bytes");

#pragma pack(push, 1)
typedef struct {
    uint32_t Magic;                    /* 0x42363554 ('T56B') */
    uint16_t Version;                  /* 1 */
    uint16_t Count;                    /* valid entries in EntryMs[] (<= 24) */
    uint32_t TotalCount;               /* total BlockIo callbacks seen */
    uint32_t TscPerMs;                 /* calibrated TSC ticks per ms */
    uint32_t EntryMs[T5600_BLOCKIO_MAX]; /* ms from Reset (TSC=0) per callback */
} T5600_BLOCKIO_LOG;
#pragma pack(pop)

_Static_assert(sizeof(T5600_BLOCKIO_LOG) == 112, "T5600_BLOCKIO_LOG must be 112 bytes");

#pragma pack(push, 1)
typedef struct {
    uint32_t Magic;            /* 'T56T' */
    uint16_t Version;          /* 1 */
    uint16_t UsbLogged;        /* <= 16 */
    uint32_t TscPerMs;
    uint32_t ConOutStartedMs;  /* ef9a3971-c1a0-4a93-bd40-5aa165f2dc3a (Protocol) */
    uint32_t ConInStartedMs;   /* 2df1e051-906d-4eff-869d-24e65378fb9e (Protocol) */
    uint32_t BbsMgrMs;         /* 04484e87-d0ea-4f15-a566-b296b0e38ecb (Protocol) */
    uint32_t AmtWrapperMs;     /* d54f49f6-0dd4-4276-b09c-dfe1fd8085f0 (Protocol) */
    uint32_t ConsoleCtrlMs;    /* f42f7782-012e-4c12-9956-49f94304f721 (Protocol) */
    uint32_t SmbiosMs;         /* 5e90a50d-6955-4a49-9032-da3812f8e8e5 (Protocol) */
    uint32_t UsbIoFirstMs;     /* 2b2f68d6-0cd2-44cf-8e8b-bba20b1b5b75 (Protocol) */
    uint32_t UsbIoLastMs;      /* 2b2f68d6-0cd2-44cf-8e8b-bba20b1b5b75 (Protocol) */
    uint32_t UsbIoCount;
    uint32_t SimplePointerMs;  /* 31878c87-0b75-11d5-9a4f-0090273fc14d (Protocol) */
    uint32_t FsFirstMs;        /* 964e5b22-6459-11d2-8e39-00a0c969723b (Protocol) */
    uint32_t FsLastMs;         /* 964e5b22-6459-11d2-8e39-00a0c969723b (Protocol) */
    uint32_t FsCount;
    uint32_t BdsConnectDoneMs; /* ef3e6fc2-24a7-4470-aff4-9166344c162e (EventGroup) */
    uint32_t BdsBeforeTseMs;   /* dbc9fd21-fad8-45b0-9e78-27158867cc93 (Protocol) */
    uint32_t UsbEntryMs[T5600_TAIL_MAX_USB];
} T5600_TAIL_LOG;
#pragma pack(pop)

_Static_assert(sizeof(T5600_TAIL_LOG) == 136, "T5600_TAIL_LOG must be 136 bytes");

#pragma pack(push, 1)
typedef struct {
    uint32_t       StartMs;
    uint32_t       DurationMs;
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
} T5600_SLOW_ENTRY;
#pragma pack(pop)

_Static_assert(sizeof(T5600_SLOW_ENTRY) == 40, "T5600_SLOW_ENTRY must be 40 bytes");

#pragma pack(push, 1)
typedef struct {
    uint32_t         Magic;
    uint16_t         Version;
    uint16_t         Count;
    uint32_t         TotalSlow;
    uint32_t         HookedDrivers;
    uint32_t         TotalStartCalls;
    uint32_t         TotalConnCalls;
    uint32_t         TscPerMs;
    uint32_t         Reserved0;
    T5600_SLOW_ENTRY Entries[T5600_SLOW_MAX];
} T5600_SLOW_LOG;
#pragma pack(pop)

_Static_assert(sizeof(T5600_SLOW_LOG) == 1952, "T5600_SLOW_LOG must be 1952 bytes");

typedef struct {
    uint64_t Signature;
    uint32_t Revision;
    uint32_t HeaderSize;
    uint32_t CRC32;
    uint32_t Reserved;
} T5600_EFI_TABLE_HEADER;

typedef EFI_STATUS (__attribute__((ms_abi)) *T5600_GET_VARIABLE)(
    const uint16_t       *VariableName,
    const T5600_EFI_GUID *VendorGuid,
    uint32_t             *Attributes,
    uint64_t             *DataSize,
    void                 *Data
);

typedef EFI_STATUS (__attribute__((ms_abi)) *T5600_SET_VARIABLE)(
    const uint16_t       *VariableName,
    const T5600_EFI_GUID *VendorGuid,
    uint32_t              Attributes,
    uint64_t              DataSize,
    const void           *Data
);

typedef struct {
    T5600_EFI_TABLE_HEADER Hdr;
    void                  *GetTime;
    void                  *SetTime;
    void                  *GetWakeupTime;
    void                  *SetWakeupTime;
    void                  *SetVirtualAddressMap;
    void                  *ConvertPointer;
    T5600_GET_VARIABLE     GetVariable;
    void                  *GetNextVariableName;
    T5600_SET_VARIABLE     SetVariable;
} T5600_EFI_RUNTIME_SERVICES;

typedef void (__attribute__((ms_abi)) *T5600_EVENT_NOTIFY)(
    EFI_EVENT Event,
    void     *Context
);

typedef EFI_STATUS (__attribute__((ms_abi)) *T5600_CREATE_EVENT)(
    uint32_t           Type,
    EFI_TPL            NotifyTpl,
    T5600_EVENT_NOTIFY NotifyFunction,
    void              *NotifyContext,
    EFI_EVENT         *Event
);

typedef EFI_STATUS (__attribute__((ms_abi)) *T5600_REGISTER_PROTOCOL_NOTIFY)(
    const T5600_EFI_GUID *Protocol,
    EFI_EVENT             Event,
    void                **Registration
);

typedef EFI_STATUS (__attribute__((ms_abi)) *T5600_CREATE_EVENT_EX)(
    uint32_t              Type,
    EFI_TPL               NotifyTpl,
    T5600_EVENT_NOTIFY    NotifyFunction,
    const void           *NotifyContext,
    const T5600_EFI_GUID *EventGroup,
    EFI_EVENT            *Event
);

typedef EFI_STATUS (__attribute__((ms_abi)) *T5600_FREE_POOL)(
    void *Buffer
);

typedef EFI_STATUS (__attribute__((ms_abi)) *T5600_HANDLE_PROTOCOL)(
    EFI_HANDLE            Handle,
    const T5600_EFI_GUID *Protocol,
    void                **Interface
);

typedef EFI_STATUS (__attribute__((ms_abi)) *T5600_CONNECT_CONTROLLER)(
    EFI_HANDLE  ControllerHandle,
    EFI_HANDLE *DriverImageHandle,
    void       *RemainingDevicePath,
    uint8_t     Recursive
);

typedef EFI_STATUS (__attribute__((ms_abi)) *T5600_LOCATE_HANDLE_BUFFER)(
    uint32_t              SearchType,
    const T5600_EFI_GUID *Protocol,
    void                 *SearchKey,
    uint64_t             *NoHandles,
    EFI_HANDLE          **Buffer
);

typedef EFI_STATUS (__attribute__((ms_abi)) *T5600_CALCULATE_CRC32)(
    void     *Data,
    uint64_t  DataSize,
    uint32_t *Crc32
);

typedef struct _T5600_EFI_DRIVER_BINDING_PROTOCOL T5600_EFI_DRIVER_BINDING_PROTOCOL;

typedef EFI_STATUS (__attribute__((ms_abi)) *T5600_DRIVER_BINDING_SUPPORTED)(
    T5600_EFI_DRIVER_BINDING_PROTOCOL *This,
    EFI_HANDLE                         ControllerHandle,
    void                              *RemainingDevicePath
);

typedef EFI_STATUS (__attribute__((ms_abi)) *T5600_DRIVER_BINDING_START)(
    T5600_EFI_DRIVER_BINDING_PROTOCOL *This,
    EFI_HANDLE                         ControllerHandle,
    void                              *RemainingDevicePath
);

struct _T5600_EFI_DRIVER_BINDING_PROTOCOL {
    T5600_DRIVER_BINDING_SUPPORTED Supported;           /* +0x00 */
    T5600_DRIVER_BINDING_START     Start;               /* +0x08 */
    void                          *Stop;                /* +0x10 */
    uint32_t                       Version;             /* +0x18 */
    uint32_t                       Pad1C;               /* +0x1C */
    EFI_HANDLE                     ImageHandle;         /* +0x20 */
    EFI_HANDLE                     DriverBindingHandle; /* +0x28 */
};

#pragma pack(push, 1)
typedef struct {
    uint8_t  Type;
    uint8_t  SubType;
    uint16_t Length;
} T5600_EFI_DEVICE_PATH_HEADER;
#pragma pack(pop)

typedef struct {
    uint32_t   Revision;     /* +0x00 */
    uint32_t   Pad0;         /* +0x04 */
    EFI_HANDLE ParentHandle; /* +0x08 */
    void      *SystemTable;  /* +0x10 */
    EFI_HANDLE DeviceHandle; /* +0x18 */
    void      *FilePath;     /* +0x20 */
} T5600_EFI_LOADED_IMAGE_PROTOCOL;

typedef struct _T5600_EFI_PCI_IO_PROTOCOL T5600_EFI_PCI_IO_PROTOCOL;

typedef EFI_STATUS (__attribute__((ms_abi)) *T5600_PCI_IO_CONFIG)(
    T5600_EFI_PCI_IO_PROTOCOL *This,
    uint32_t                   Width,
    uint32_t                   Offset,
    uint64_t                   Count,
    void                      *Buffer
);

typedef EFI_STATUS (__attribute__((ms_abi)) *T5600_PCI_IO_GET_LOCATION)(
    T5600_EFI_PCI_IO_PROTOCOL *This,
    uint64_t                  *SegmentNumber,
    uint64_t                  *BusNumber,
    uint64_t                  *DeviceNumber,
    uint64_t                  *FunctionNumber
);

struct _T5600_EFI_PCI_IO_PROTOCOL {
    void                     *PollMem;       /* +0x00 */
    void                     *PollIo;        /* +0x08 */
    void                     *MemRead;       /* +0x10 */
    void                     *MemWrite;      /* +0x18 */
    void                     *IoRead;        /* +0x20 */
    void                     *IoWrite;       /* +0x28 */
    T5600_PCI_IO_CONFIG       PciRead;       /* +0x30 */
    T5600_PCI_IO_CONFIG       PciWrite;      /* +0x38 */
    void                     *CopyMem;       /* +0x40 */
    void                     *Map;           /* +0x48 */
    void                     *Unmap;         /* +0x50 */
    void                     *AllocateBuffer;/* +0x58 */
    void                     *FreeBuffer;    /* +0x60 */
    void                     *Flush;         /* +0x68 */
    T5600_PCI_IO_GET_LOCATION GetLocation;   /* +0x70 */
};

typedef struct {
    T5600_EFI_TABLE_HEADER        Hdr;                  /* +0x000 */
    void                         *RaiseTPL;             /* +0x018 */
    void                         *RestoreTPL;           /* +0x020 */
    void                         *AllocatePages;        /* +0x028 */
    void                         *FreePages;            /* +0x030 */
    void                         *GetMemoryMap;         /* +0x038 */
    void                         *AllocatePool;         /* +0x040 */
    T5600_FREE_POOL               FreePool;             /* +0x048 */
    T5600_CREATE_EVENT            CreateEvent;          /* +0x050 */
    void                         *SetTimer;             /* +0x058 */
    void                         *WaitForEvent;         /* +0x060 */
    void                         *SignalEvent;          /* +0x068 */
    void                         *CloseEvent;           /* +0x070 */
    void                         *CheckEvent;           /* +0x078 */
    void                         *InstallProtocolInterface;   /* +0x080 */
    void                         *ReinstallProtocolInterface; /* +0x088 */
    void                         *UninstallProtocolInterface; /* +0x090 */
    T5600_HANDLE_PROTOCOL         HandleProtocol;       /* +0x098 */
    void                         *Reserved;             /* +0x0A0 */
    T5600_REGISTER_PROTOCOL_NOTIFY RegisterProtocolNotify; /* +0x0A8 */
    void                         *LocateHandle;         /* +0x0B0 */
    void                         *LocateDevicePath;     /* +0x0B8 */
    void                         *InstallConfigurationTable; /* +0x0C0 */
    void                         *LoadImage;            /* +0x0C8 */
    void                         *StartImage;           /* +0x0D0 */
    void                         *Exit;                 /* +0x0D8 */
    void                         *UnloadImage;          /* +0x0E0 */
    void                         *ExitBootServices;     /* +0x0E8 */
    void                         *GetNextMonotonicCount;/* +0x0F0 */
    void                         *Stall;                /* +0x0F8 */
    void                         *SetWatchdogTimer;     /* +0x100 */
    T5600_CONNECT_CONTROLLER      ConnectController;    /* +0x108 */
    void                         *DisconnectController; /* +0x110 */
    void                         *OpenProtocol;         /* +0x118 */
    void                         *CloseProtocol;        /* +0x120 */
    void                         *OpenProtocolInformation; /* +0x128 */
    void                         *ProtocolsPerHandle;   /* +0x130 */
    T5600_LOCATE_HANDLE_BUFFER    LocateHandleBuffer;   /* +0x138 */
    void                         *LocateProtocol;       /* +0x140 */
    void                         *InstallMultipleProtocolInterfaces; /* +0x148 */
    void                         *UninstallMultipleProtocolInterfaces; /* +0x150 */
    T5600_CALCULATE_CRC32         CalculateCrc32;       /* +0x158 */
    void                         *CopyMem;              /* +0x160 */
    void                         *SetMem;               /* +0x168 */
    T5600_CREATE_EVENT_EX         CreateEventEx;        /* +0x170 */
} T5600_EFI_BOOT_SERVICES;

typedef struct {
    T5600_EFI_TABLE_HEADER      Hdr;              /* +0x00 */
    uint16_t                   *FirmwareVendor;   /* +0x18 */
    uint32_t                    FirmwareRevision; /* +0x20 */
    uint32_t                    Pad24;            /* +0x24 */
    EFI_HANDLE                  ConsoleInHandle;  /* +0x28 */
    void                       *ConIn;            /* +0x30 */
    EFI_HANDLE                  ConsoleOutHandle; /* +0x38 */
    void                       *ConOut;           /* +0x40 */
    EFI_HANDLE                  StandardErrorHandle; /* +0x48 */
    void                       *StdErr;           /* +0x50 */
    T5600_EFI_RUNTIME_SERVICES *RuntimeServices;  /* +0x58 */
    T5600_EFI_BOOT_SERVICES    *BootServices;     /* +0x60 */
} T5600_EFI_SYSTEM_TABLE;

static inline uint64_t t5600_rdtsc(void) {
    uint32_t lo, hi;
    __asm__ volatile ("rdtsc" : "=a"(lo), "=d"(hi));
    return ((uint64_t)hi << 32) | lo;
}

#endif /* T5600_SHARED_H */
