def rupees(paise):
    """12543000 paise -> ₹1,25,430.00 (Indian digit grouping)."""
    whole, part = divmod(abs(int(paise or 0)), 100)
    digits = str(whole)
    head, tail = digits[:-3], digits[-3:]
    while len(head) > 2:
        tail, head = head[-2:] + "," + tail, head[:-2]
    return ("-" if paise and paise < 0 else "") + "₹" + (head + "," if head else "") + f"{tail}.{part:02}"
