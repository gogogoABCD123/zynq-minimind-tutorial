extern "C" void mv(unsigned w,unsigned x,unsigned y,unsigned m,unsigned n,float *mem) {
#pragma HLS INTERFACE m_axi port=mem offset=off bundle=ram max_read_burst_length=64
#pragma HLS INTERFACE s_axilite port=w bundle=bus offset=0x10
#pragma HLS INTERFACE s_axilite port=x bundle=bus offset=0x18
#pragma HLS INTERFACE s_axilite port=y bundle=bus offset=0x20
#pragma HLS INTERFACE s_axilite port=m bundle=bus offset=0x28
#pragma HLS INTERFACE s_axilite port=n bundle=bus offset=0x30
#pragma HLS INTERFACE s_axilite port=return bundle=bus
    float buf[1408];
    for(unsigned j=0;j<n;j++) {
#pragma HLS PIPELINE II=1
        buf[j]=mem[x+j];
    }
    for(unsigned i=0;i<m;i++) {
        float a[16];
#pragma HLS ARRAY_PARTITION variable=a complete
        for(int k=0;k<16;k++) a[k]=0;
        for(unsigned j=0;j<n;j++) {
#pragma HLS PIPELINE II=1
#pragma HLS DEPENDENCE variable=a inter true distance=16
            a[j&15]+=buf[j]*mem[w+i*n+j];
        }
        for(int s=8;s;s>>=1) for(int k=0;k<s;k++) a[k]+=a[k+s];
        mem[y+i]=a[0];
    }
}
