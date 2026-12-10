SECTIONS
{
    . = 0x1800045a0;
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

sym_gRT               = 0x1800043a0;
Orig_CsmVideo_Filter  = 0x180001792;
Orig_CsmVideo_Accept  = 0x1800017cf;
