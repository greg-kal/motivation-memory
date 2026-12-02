// Render the Markdown used in answer cards. All model text stays in text nodes.
function renderAnswer(source) {
  const answer = document.createElement('div');
  answer.className = 'answer';

  function inline(parent, text) {
    const spans = /(`)([^`\n]+)\1|(\*\*|__)(\S(?:[^\n]*?\S)?)\3|(\*)(\S(?:[^\n]*?\S)?)\5/g;
    let offset = 0;
    for (const match of text.matchAll(spans)) {
      parent.append(text.slice(offset, match.index));
      const tag = match[1] ? 'code' : match[3] ? 'strong' : 'em';
      const span = document.createElement(tag);
      span.textContent = match[2] || match[4] || match[6];
      parent.append(span);
      offset = match.index + match[0].length;
    }
    parent.append(text.slice(offset));
  }

  let paragraph, list, code;
  for (const line of source.replace(/\r\n?/g, '\n').split('\n')) {
    if (/^\s*```/.test(line)) {
      if (code) {
        code = null;
      } else {
        const pre = document.createElement('pre');
        code = document.createElement('code');
        pre.append(code);
        answer.append(pre);
      }
      paragraph = list = null;
      continue;
    }
    if (code) {
      code.append(line + '\n');
      continue;
    }
    if (!line.trim()) {
      paragraph = list = null;
      continue;
    }
    const item = line.match(/^\s*(?:([-*+])|(\d+)\.)\s+(.+)$/);
    if (item) {
      const tag = item[1] ? 'ul' : 'ol';
      if (list?.localName !== tag) {
        list = document.createElement(tag);
        if (tag === 'ol') list.start = Number(item[2]);
        answer.append(list);
      }
      const li = document.createElement('li');
      inline(li, item[3]);
      list.append(li);
      paragraph = null;
      continue;
    }
    list = null;
    const heading = line.match(/^#{1,6}\s+(.+)$/);
    if (heading) {
      const title = document.createElement('h3');
      inline(title, heading[1]);
      answer.append(title);
      paragraph = null;
      continue;
    }
    if (!paragraph) {
      paragraph = document.createElement('p');
      answer.append(paragraph);
    } else {
      paragraph.append('\n');
    }
    inline(paragraph, line);
  }
  return answer;
}
