/* Position-independent photo worker, linked separately from the host. */
ENTRY(ui_start)
SECTIONS {
    . = 0;
    .text : { *(.text*) *(.rodata*) }
    .data : { *(.data*) *(.got*) }
    .bss (NOLOAD) : { *(.bss*) }
    end_guest = .;
    /DISCARD/ : { *(.ARM.exidx*) *(.ARM.extab*) }
    ASSERT(SIZEOF(.data)==0, "unexpected address data")
}
