// A minimal fake document: just the DOM the player uses, so its tests run in node without a browser.

class FakeClassList {
  constructor(node) { this.node = node; }

  contains(name) { return this.node.className.split(' ').includes(name); }
}

export class FakeElement {
  constructor(tag) {
    this.tagName = tag.toUpperCase();
    this.children = [];
    this.attributes = new Map();
    this.listeners = new Map();
    this.className = '';
    this.hidden = false;
    this.ownText = '';
    this.classList = new FakeClassList(this);
  }

  get textContent() { return this.ownText + this.children.map((child) => child.textContent).join(''); }

  set textContent(text) { this.ownText = String(text); this.children = []; }

  get value() {
    if (this.tagName === 'SELECT') return this.children[0]?.getAttribute('value') ?? '';
    return this.attributes.get('value') ?? '';
  }

  append(...nodes) { this.children.push(...nodes); }

  replaceChildren(...nodes) { this.children = [...nodes]; }

  setAttribute(name, value) { this.attributes.set(name, String(value)); }

  getAttribute(name) { return this.attributes.get(name) ?? null; }

  addEventListener(type, listener) { this.listeners.set(type, listener); }

  click() { this.listeners.get('click')?.(); }

  scrollIntoView() {}

  descendants() { return this.children.flatMap((child) => [child, ...child.descendants()]); }

  findAll(tag, text) {
    return this.descendants().filter((node) => node.tagName === tag.toUpperCase()
      && (text === undefined || node.textContent === text));
  }

  byClass(className) {
    const node = this.descendants().find((child) => child.classList.contains(className));
    if (!node) throw new Error(`no element with class '${className}'`);
    return node;
  }

  find(tag, text) {
    const [node] = this.findAll(tag, text);
    if (!node) throw new Error(`no <${tag}> with text '${text}'`);
    return node;
  }
}

export class FakeDocument {
  createElement(tag) { return new FakeElement(tag); }
}

export class FakeAudio {
  constructor() { this.played = []; this.paused = true; }

  addEventListener() {}

  play() { this.played.push(this.src); this.paused = false; return Promise.resolve(); }

  pause() { this.paused = true; }
}
