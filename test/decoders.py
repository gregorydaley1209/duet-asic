"""Decoders written from the protocol definitions. They see wires only and share no code with the chip."""
def i2c(tr):                                   # tr: list of (scl, sda) samples
    out=[];bits=[];on=False;p=tr[0]
    for s in tr[1:]:
        if s[0] and p[0] and s[1]!=p[1]:
            out.append('P' if s[1] else 'S');on=not s[1];bits=[]
        elif on and s[0] and not p[0]:
            bits.append(s[1])
            if len(bits)==9: out.append((int(''.join(map(str,bits[:8])),2),bits[8]));bits=[]
        p=s
    return out
def spi(tr):                                   # (cs, sck, mosi, miso)
    out=[];a=b=n=0;p=tr[0]
    for s in tr[1:]:
        if s[0]: a=b=n=0
        elif s[1] and not p[1]:
            a=a<<1|s[2];b=b<<1|s[3];n+=1
            if n==8: out.append((a,b));a=b=n=0
        p=s
    return out
def uart(tr,T):
    out=[];i=1
    while i<len(tr):
        if tr[i-1] and not tr[i] and i+10*T<len(tr):
            out.append(sum(tr[int(i+T*(1.5+k))]<<k for k in range(8)));i+=int(9.4*T)
        i+=1
    return out
def can(tr,T):
    """CAN 2.0A frames from a sampled bus. Resynchronises on falling edges, removes stuffing, checks CRC-15."""
    out=[];i=1;n=len(tr)
    while i<n:
        if not(tr[i-1] and not tr[i]): i+=1;continue
        raw=[];t=i;err=None;bits=[];need=19+15;run=0;last=None
        while True:
            e=[k for k in range(int(t)+1,min(int(t+T),n)) if tr[k-1] and not tr[k]]     # resync edge within the bit
            if e and e[0]-t<T*.3: t=e[0]
            s=int(t+T*.75)
            if s>=n: return out
            b=tr[s];t+=T
            if e and e[0]>=t-T*.3: t=e[0]
            if run==5:
                if b==last: err='stuff';break
                run=1;last=b;continue
            if len(bits)==need: break
            bits.append(b);run=run+1 if b==last else 1;last=b
            if len(bits)==19: need=19+8*min(8,int(''.join(map(str,bits[15:19])),2))+15
            if len(bits)==need and run<5: s=int(t+T*.75);b=tr[s];t+=T;break
        if err: out.append(err);i=int(t)+11*T;continue
        crc=0
        for x in bits[:-15]:
            crc=((crc<<1)^(0x4599 if (crc>>14&1)^x else 0))&0x7fff
        v=lambda a,b:int('0'+''.join(map(str,bits[a:b])),2)
        ack=tr[int(t+T*.75)]
        out.append((v(1,12),[v(19+8*k,27+8*k) for k in range((need-34)//8)],'ok' if crc==v(need-15,need) else 'crc','ack' if not ack else 'noack'))
        i=int(t+9*T)
    return out
