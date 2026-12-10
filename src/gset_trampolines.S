.text

.global Tramp_HorizLine
.global Tramp_VertLine
.global Tramp_DrawTextView
.global Tramp_LineView
.global Tramp_DrawRleBitmap

/* Entry: [rsp+0x28] = uint16_t Color (MS x64 ABI, rsp = 8 mod 16) */
Tramp_HorizLine:
    cmpb $0, gTheme(%rip)
    je .Lhl_orig
    push %rcx
    push %rdx
    push %r8
    push %r9
    push %r10
    push %r11
    sub $0x28, %rsp
    movzwl 0x80(%rsp), %ecx
    call MapBgColor
    movw %ax, 0x80(%rsp)
    add $0x28, %rsp
    pop %r11
    pop %r10
    pop %r9
    pop %r8
    pop %rdx
    pop %rcx
.Lhl_orig:
    mov %rdi, 0x8(%rsp)
    jmp Orig_HorizLine_Cont

/* Entry: [rsp+0x28] = uint16_t Color (MS x64 ABI, rsp = 8 mod 16) */
Tramp_VertLine:
    cmpb $0, gTheme(%rip)
    je .Lvl_orig
    push %rcx
    push %rdx
    push %r8
    push %r9
    push %r10
    push %r11
    sub $0x28, %rsp
    movzwl 0x80(%rsp), %ecx
    call MapBgColor
    movw %ax, 0x80(%rsp)
    add $0x28, %rsp
    pop %r11
    pop %r10
    pop %r9
    pop %r8
    pop %rdx
    pop %rcx
.Lvl_orig:
    mov %rdi, 0x8(%rsp)
    jmp Orig_VertLine_Cont

/* Entry: r9 = PegColor *pColor */
Tramp_DrawTextView:
    cmpb $0, gTheme(%rip)
    je .Ldt_orig
    test %r9, %r9
    jz .Ldt_orig
    push %rcx
    push %rdx
    push %r8
    push %r9
    push %r10
    push %r11
    sub $0x28, %rsp
    mov %r9, %rcx
    call MapPegColor
    add $0x28, %rsp
    pop %r11
    pop %r10
    pop %r9
    mov %rax, %r9
    pop %r8
    pop %rdx
    pop %rcx
.Ldt_orig:
    mov %r9, 0x20(%rsp)
    jmp Orig_DrawTextView_Cont

/* Entry: edx=xStart, r8d=yStart, r9d=xEnd, [rsp+0x28]=yEnd, [rsp+0x38]=PegColor* */
Tramp_LineView:
    cmpb $0, gTheme(%rip)
    je .Llv_orig
    cmp %r8d, 0x28(%rsp)
    je .Llv_orig
    cmp %edx, %r9d
    je .Llv_orig
    cmpq $0, 0x38(%rsp)
    je .Llv_orig
    push %rcx
    push %rdx
    push %r8
    push %r9
    push %r10
    push %r11
    sub $0x28, %rsp
    mov 0x90(%rsp), %rcx
    call MapLineColor
    mov %rax, 0x90(%rsp)
    add $0x28, %rsp
    pop %r11
    pop %r10
    pop %r9
    pop %r8
    pop %rdx
    pop %rcx
.Llv_orig:
    mov %rbx, 0x10(%rsp)
    jmp Orig_LineView_Cont

/* Entry: rcx=scr, edx=Where, r8=View(PegRect by value), r9=PegBitmap* */
Tramp_DrawRleBitmap:
    cmpb $0, gTheme(%rip)
    je .Lrle_orig
    lea sym_gDellLogo(%rip), %rax
    cmp %rax, %r9
    jne .Lrle_orig
    jmp DrawDarkDellLogo
.Lrle_orig:
    mov %r8, 0x18(%rsp)
    jmp Orig_DrawRleBitmap_Cont
