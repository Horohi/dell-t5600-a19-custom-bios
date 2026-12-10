.text
.global Tramp_CsmVideoFilter

/* Replaces 5-byte 0x18000178d: cmp %dil, %r14b; je 0x1800017cf */
Tramp_CsmVideoFilter:
    cmpb $0, gCsmChecked(%rip)
    jne .Lcv_decided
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
    call CsmCheckArmOnce
    mov %rbp, %rsp
    pop %rbp
    pop %r11
    pop %r10
    pop %r9
    pop %r8
    pop %rdx
    pop %rcx
    pop %rax
.Lcv_decided:
    cmpb $0, gCsmUnlocked(%rip)
    jne Orig_CsmVideo_Accept
    cmp %dil, %r14b
    je Orig_CsmVideo_Accept
    jmp Orig_CsmVideo_Filter
