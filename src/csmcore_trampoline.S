.text
.global Tramp_CsmCoreSkipScu

/* Replaces 5-byte 0x180000385: cmpb $0x1, 0x40(%rsp) */
Tramp_CsmCoreSkipScu:
    cmpb $0, gScuChecked(%rip)
    jne .Lscu_decided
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
    call CsmCoreCheckSkipScu
    mov %rbp, %rsp
    pop %rbp
    pop %r11
    pop %r10
    pop %r9
    pop %r8
    pop %rdx
    pop %rcx
    pop %rax
.Lscu_decided:
    cmpb $0, gScuSkip(%rip)
    jne Orig_CsmCore_ForceSkip
    cmpb $0x1, 0x40(%rsp)
    jmp Orig_CsmCore_Cont
