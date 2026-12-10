SECTIONS
{
    . = 0x18002e0c0;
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

sym_gBS              = 0x18002ac10;
Orig_Amitse_LoopCont = 0x18000b8c3;
Orig_Amitse_SetMode  = 0x18000b92c;
