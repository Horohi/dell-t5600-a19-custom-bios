.text
.global Tramp_AmitsePickMode

/* Replaces 5-byte 0x18000b8be: mov %rdi, %rbx; cmp %edi, (%rax) */
Tramp_AmitsePickMode:
    push %rcx
    push %rdx
    push %r8
    push %r9
    push %r10
    push %r11
    /* 6 pushes = 0x30 bytes -> orig [rsp+0x150/0x158] are at [rsp+0x180/0x188] */
    mov %r12, %rcx
    lea 0x180(%rsp), %rdx
    lea 0x188(%rsp), %r8
    push %rbp
    mov %rsp, %rbp
    and $-16, %rsp
    sub $0x20, %rsp
    call AmitsePickBestMode
    mov %rbp, %rsp
    pop %rbp
    pop %r11
    pop %r10
    pop %r9
    pop %r8
    pop %rdx
    pop %rcx
    test %eax, %eax
    js .Lam_fallback
    mov %eax, %ebx
    jmp Orig_Amitse_SetMode
.Lam_fallback:
    mov 0x18(%r12), %rax
    mov %rdi, %rbx
    cmp %edi, (%rax)
    jmp Orig_Amitse_LoopCont
