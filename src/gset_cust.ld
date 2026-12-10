SECTIONS
{
    . = 0x180071940;
    .cust : {
        *(.text .text.*)
        *(.rodata .rodata.*)
        . = ALIGN(8);
        *(.data .data.*)
        . = ALIGN(8);
        *(.bss .bss.* COMMON)
    }
    /DISCARD/ : {
        *(.note*)
        *(.comment*)
        *(.eh_frame*)
        *(.eh_frame_hdr*)
    }
}

/* Anchored symbols inside stock GSet PE32+ image (ImageBase = 0x180000000) */
sym_gRT               = 0x18006dcc0;
sym_gMpPresentation   = 0x18006a068;
sym_gMpScreen         = 0x18006a070;
sym_gMainWindow       = 0x18006dc28;
sym_gStockPal         = 0x180068230;
sym_gDellLogo         = 0x180068590;

Orig_ReadKey          = 0x180000fac;
Orig_Invalidate       = 0x18000fba0;
Orig_SetPalette       = 0x18001dab0;
Orig_HorizLine_Cont   = 0x18001cfe1;
Orig_VertLine_Cont    = 0x18001d03d;
Orig_DrawTextView_Cont = 0x18001d739;
Orig_LineView_Cont    = 0x18001ca1d;
Orig_DrawRleBitmap_Cont = 0x18001dd0d;
