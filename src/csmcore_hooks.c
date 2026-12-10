#include "t5600_shared.h"

#define EFI_SUCCESS 0ULL
#define T5600_NV_BS_RT \
    (EFI_VARIABLE_NON_VOLATILE | EFI_VARIABLE_BOOTSERVICE_ACCESS | EFI_VARIABLE_RUNTIME_ACCESS)

extern T5600_EFI_RUNTIME_SERVICES * volatile sym_gRT;

volatile uint8_t gScuChecked = 0U;
volatile uint8_t gScuSkip    = 0U;

static const T5600_EFI_GUID gT5600Guid = T5600_CUSTOM_GUID_INIT;
static const uint16_t gVarSkipScuName[] = u"T5600SkipScu";

void __attribute__((ms_abi)) CsmCoreCheckSkipScu(void) {
    gScuChecked = 1U;
    gScuSkip = 0U;

    T5600_EFI_RUNTIME_SERVICES *rt = sym_gRT;
    if (!rt || !rt->GetVariable || !rt->SetVariable) {
        return;
    }

    uint32_t attr = 0U;
    uint64_t sz = sizeof(uint8_t);
    uint8_t val = 0U;
    EFI_STATUS st = rt->GetVariable(gVarSkipScuName, &gT5600Guid, &attr, &sz, &val);
    if (st != EFI_SUCCESS || sz < 1ULL) {
        return;
    }

    if (val == 1U) {
        uint8_t zero = 0U;
        EFI_STATUS wst = rt->SetVariable(
            gVarSkipScuName,
            &gT5600Guid,
            attr ? attr : T5600_NV_BS_RT,
            sizeof(zero),
            &zero
        );
        if (wst == EFI_SUCCESS) {
            gScuSkip = 1U;
        }
    } else if (val == 2U) {
        gScuSkip = 1U;
    }
}
