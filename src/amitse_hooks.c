#include "t5600_shared.h"

#define EFI_SUCCESS 0ULL

typedef struct {
    uint32_t Version;
    uint32_t HorizontalResolution;
    uint32_t VerticalResolution;
} T5600_GOP_MODE_INFO;

typedef struct {
    uint32_t             MaxMode;
    uint32_t             Mode;
    T5600_GOP_MODE_INFO *Info;
    uint64_t             SizeOfInfo;
    uint64_t             FrameBufferBase;
    uint64_t             FrameBufferSize;
} T5600_GOP_PROTOCOL_MODE;

typedef struct T5600_GOP_PROTO_S T5600_GOP_PROTO;

typedef EFI_STATUS (__attribute__((ms_abi)) *T5600_GOP_QUERY_MODE)(
    T5600_GOP_PROTO      *This,
    uint32_t              ModeNumber,
    uint64_t             *SizeOfInfo,
    T5600_GOP_MODE_INFO **Info
);

struct T5600_GOP_PROTO_S {
    T5600_GOP_QUERY_MODE     QueryMode;
    void                    *SetMode;
    void                    *Blt;
    T5600_GOP_PROTOCOL_MODE *Mode;
};

typedef EFI_STATUS (__attribute__((ms_abi)) *T5600_FREE_POOL)(void *Buffer);

extern T5600_EFI_BOOT_SERVICES * volatile sym_gBS;

int32_t __attribute__((ms_abi)) AmitsePickBestMode(
    T5600_GOP_PROTO *gop,
    uint32_t *outW,
    uint32_t *outH
) {
    if (!gop || !gop->QueryMode || !gop->Mode) {
        return -1;
    }

    uint32_t max_mode = gop->Mode->MaxMode;
    uint32_t limit = (max_mode <= 128U) ? max_mode : 128U;
    T5600_EFI_BOOT_SERVICES *bs = sym_gBS;
    T5600_FREE_POOL free_pool = (bs && bs->FreePool) ? (T5600_FREE_POOL)bs->FreePool : 0;

    int32_t mode1080 = -1;
    int32_t mode800  = -1;

    for (uint32_t m = 0; m < limit; ++m) {
        uint64_t sz = 0;
        T5600_GOP_MODE_INFO *info = 0;
        EFI_STATUS st = gop->QueryMode(gop, m, &sz, &info);
        if (st == EFI_SUCCESS && info) {
            if (info->HorizontalResolution == 1920U && info->VerticalResolution == 1080U) {
                if (mode1080 < 0) {
                    mode1080 = (int32_t)m;
                }
            } else if (info->HorizontalResolution == 800U && info->VerticalResolution == 600U) {
                if (mode800 < 0) {
                    mode800 = (int32_t)m;
                }
            }
            if (free_pool) {
                free_pool(info);
            }
        }
    }

    if (mode1080 >= 0) {
        if (outW) *outW = 1920U;
        if (outH) *outH = 1080U;
        return mode1080;
    }
    if (mode800 >= 0) {
        if (outW) *outW = 800U;
        if (outH) *outH = 600U;
        return mode800;
    }
    return -1;
}
