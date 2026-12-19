// Silent output. The only destination for these mono samples is the page's in-memory buffer.
class ShopperPCM extends AudioWorkletProcessor {
  process(inputs) {
    const frame = inputs[0]?.[0]
    if (frame?.length) {
      const copy = frame.slice()
      this.port.postMessage(copy.buffer, [copy.buffer])
    }
    return true
  }
}
registerProcessor('shopper-pcm', ShopperPCM)

