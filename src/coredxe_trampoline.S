.text
.global Tramp_CoreDxeCheckPs2Mouse
.global Tramp_CoreDxeSkipPs2Mouse

/* Replaces 7-byte 0x180008828: mov 0x180027058(%rip), %rax (before RaiseTPL) */
Tramp_CoreDxeCheckPs2Mouse:
    cmpb $0, gPs2Checked(%rip)
    jne .Lps2_done
    push %rax
    push %rcx
    push %rdx
    push %r8
    push %r9
    push %r10
    push %r11
    push %rbp
    mov %rsp, %rbp
    and $-16, %rsp
    sub $0x20, %rsp
    call CoreDxeCheckSkipPs2Mouse
    mov %rbp, %rsp
    pop %rbp
    pop %r11
    pop %r10
    pop %r9
    pop %r8
    pop %rdx
    pop %rcx
    pop %rax
.Lps2_done:
    mov sym_gST(%rip), %rax
    jmp Orig_Ps2CtlStart_Cont

/* Replaces 5-byte 0x180016cde: call 0x180019140 (inside InitKeyboard @ TPL_NOTIFY) */
Tramp_CoreDxeSkipPs2Mouse:
    cmpb $0, gPs2MouseSkip(%rip)
    je Orig_DetectMouse
    movabs $0x8000000000000007, %rax
    ret
