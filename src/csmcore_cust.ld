SECTIONS
{
    . = 0x18000e880;
    .cust : {
        *(.text .text.*)
        *(.rodata .rodata.*)
        . = ALIGN(8);
        *(.data .data.*)
        . = ALIGN(8);
        *(.bss .bss.* COMMON)
        BYTE(0);
    }
    /DISCARD/ : {
        *(.note*)
        *(.comment*)
        *(.eh_frame*)
        *(.eh_frame_hdr*)
    }
}

sym_gRT                = 0x18000ce80;
Orig_CsmCore_Cont      = 0x18000038a;
Orig_CsmCore_ForceSkip = 0x18000038c;
