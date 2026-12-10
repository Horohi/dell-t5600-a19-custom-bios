SECTIONS
{
    . = 0x1800a9340;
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

sym_gRT               = 0x180026fa8;
sym_gST               = 0x180027058;
Orig_Ps2CtlStart_Cont = 0x18000882f;
Orig_DetectMouse      = 0x180019140;
