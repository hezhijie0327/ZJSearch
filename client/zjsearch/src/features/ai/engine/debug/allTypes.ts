// SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0

import { base, call, calls, GALLERY_IMAGE, settled, usage } from "@/features/ai/engine/debug/shared.ts";
import type { DebugScenario } from "@/features/ai/engine/debug/types.ts";

const QUESTION = "把社团纸飞机的各种资料类型都拉出来看看?";
const THUMB = GALLERY_IMAGE;

/** EVERY source type in ONE rail: the source card wears its type's own
    anatomy -- a general page with a picture, an image (resolution), a video
    (poster + in-place player), a file (name/size/type), a torrent
    (seeders/leechers + magnet), music (audio player), a paper
    (date/authors/venue + PDF/HTML/DOI), a package (version/license), a
    code hit (highlighted block), a map point (OSM preview) and a dictionary
    entry.  The QA surface for the rail's per-type cards. */
export const ALL_TYPES_STAGE: DebugScenario = {
  id: "all-types",
  name: "全类型来源",
  label:
    "source cards of every type (image · video · audio · file · torrent · paper · package · code · map · dictionary)",
  q: QUESTION,
  mode: "balanced",
  events: [
    { e: "client.start", runNo: 1, q: QUESTION, mode: "balanced" },
    { ...base },
    { e: "phase", name: "research" },
    { e: "say", id: 1, t: "一次混合检索:每个垂直各取一条,专门看来源卡的各类形态。" },
    calls([
      call(1, "search_web", "社团 纸飞机 资料", {
        category: "images",
        query: "社团 纸飞机 资料",
      }),
    ]),
    {
      e: "sources",
      items: [
        // a GENERAL page that happens to carry a picture
        {
          n: 1,
          round: 1,
          id: 1,
          title: "纸飞机 - 维基百科",
          url: "https://zh.wikipedia.org/wiki/纸飞机",
          netloc: "zh.wikipedia.org",
          favicon: "",
          category: "general",
          img: THUMB,
          content: "纸飞机是纸折成的玩具飞机，常见于手工课与飞行距离比赛。",
          engines: ["wikipedia"],
          score: 0.8,
        },
        // an IMAGE result (the resolution badge)
        {
          n: 2,
          round: 1,
          id: 1,
          title: "社团纸飞机比赛现场",
          url: "https://example.org/photos/paper-plane-contest",
          netloc: "example.org",
          favicon: "",
          category: "images",
          img: THUMB,
          resolution: "1920×1080",
          content: "操场上的纸飞机比赛,第一名飞出 15.8 米。",
          engines: ["quark images"],
          score: 0.6,
        },
        // a VIDEO (poster + runtime + the in-place player)
        {
          n: 3,
          round: 1,
          id: 1,
          title: "纸飞机滑翔形折法教学",
          url: "https://www.youtube.com/watch?v=demo",
          netloc: "www.youtube.com",
          favicon: "",
          category: "videos",
          img: THUMB,
          iframe_src: "https://www.youtube-nocookie.com/embed/demo",
          length_seconds: 241,
          content: "从压痕到机翼角度,一步步折出滞空最久的滑翔形。",
          engines: ["youtube"],
          score: 0.5,
        },
        // a FILE (name / size / type)
        {
          n: 4,
          round: 1,
          id: 1,
          title: "paper-plane-plans-2026.zip",
          url: "https://example.org/files/paper-plane-plans-2026.zip",
          netloc: "example.org",
          favicon: "",
          category: "files",
          filename: "paper-plane-plans-2026.zip",
          filesize: "12.4 MB",
          mimetype: "application/zip",
          content: "社团 2026 年的图纸与计分表归档。",
          engines: ["example files"],
          score: 0.3,
        },
        // a TORRENT (health + magnet + the .torrent file)
        {
          n: 5,
          round: 1,
          id: 1,
          title: "paper-plane-plans-2026.tar.gz.torrent",
          url: "https://example.org/torrents/paper-plane-plans-2026",
          netloc: "example.org",
          favicon: "",
          category: "files",
          filesize: "12.4 MB",
          files: 1,
          seed: 86,
          leech: 4,
          magnetlink: "magnet:?xt=urn:btih:demo",
          torrentfile: "https://example.org/torrents/paper-plane-plans-2026.torrent",
          content: "同一份图纸的种子版本,做种多、下载快。",
          engines: ["example torrents"],
          score: 0.2,
        },
        // MUSIC (the audio player)
        {
          n: 6,
          round: 1,
          id: 1,
          title: "纸飞机 · 社团主题曲",
          url: "https://example.org/music/paper-plane-theme",
          netloc: "example.org",
          favicon: "",
          category: "music",
          audio_src: "https://example.org/music/paper-plane-theme.mp3",
          content: "社团每年比赛开场放的那首歌。",
          engines: ["example music"],
          score: 0.2,
        },
        // a PAPER (date · authors · venue + PDF/HTML/DOI)
        {
          n: 7,
          round: 1,
          id: 1,
          title: "纸飞机气动外形与滞空时间的关系",
          url: "https://arxiv.org/abs/2601.01234",
          netloc: "arxiv.org",
          favicon: "",
          category: "science",
          authors: ["李雷", "韩梅梅", "王小明", "张伟"],
          journal: "Journal of Paper Flight",
          volume: "12",
          pages: "34-48",
          doi: "10.1234/jpf.2026.012",
          pdf_url: "https://arxiv.org/pdf/2601.01234",
          html_url: "https://arxiv.org/abs/2601.01234v1",
          published_date: "2026-01-08",
          content: "对比 12 种折法的风洞数据:翼展与重心的配比决定了滞空的极限。",
          engines: ["arxiv"],
          score: 0.2,
        },
        // a PACKAGE (version / license)
        {
          n: 8,
          round: 1,
          id: 1,
          title: "paperplane 1.4.2 · PyPI",
          url: "https://pypi.org/project/paperplane/",
          netloc: "pypi.org",
          favicon: "",
          category: "packages",
          package_name: "paperplane",
          version: "1.4.2",
          license_name: "MIT",
          content: "把纸飞机图纸参数化的 Python 小工具:翼展、重心、配重一次算完。",
          engines: ["pypi"],
          score: 0.2,
        },
        // a CODE hit (the highlighted block)
        {
          n: 9,
          round: 1,
          id: 1,
          title: "fold.py · paper-plane-club",
          url: "https://grep.app/search?q=wingspan",
          netloc: "grep.app",
          favicon: "",
          category: "code",
          code_html:
            '<span class="k">def</span> <span class="nf">fold</span>(<span class="n">wingspan</span>, <span class="n">cg</span>):\n    <span class="k">return</span> <span class="n">wingspan</span> <span class="o">/</span> <span class="n">cg</span>',
          content: "社团计分脚本里的核心一行:翼展除以重心位置。",
          engines: ["grep.app"],
          score: 0.1,
        },
        // a MAP point (the OSM preview cell)
        {
          n: 10,
          round: 1,
          id: 1,
          title: "纸飞机比赛场地",
          url: "https://www.openstreetmap.org/#map=16/31.2304/121.4737",
          netloc: "www.openstreetmap.org",
          favicon: "",
          category: "map",
          latitude: 31.2304,
          longitude: 121.4737,
          content: "操场西南角,顺风起飞的起点。",
          engines: ["openstreetmap"],
          score: 0.1,
        },
        // a DICTIONARY entry
        {
          n: 11,
          round: 1,
          id: 1,
          title: "paper plane",
          url: "https://en.wiktionary.org/wiki/paper_plane",
          netloc: "en.wiktionary.org",
          favicon: "",
          category: "dictionaries",
          content: "IPA(key): /ˈpeɪpə pleɪn/ · 名词: a toy aircraft folded from paper.",
          engines: ["wiktionary"],
          score: 0.1,
        },
      ],
    },
    {
      e: "call",
      id: 1,
      call: 1,
      status: "ok",
      n: 11,
      ms: 1180,
      feed: "plan: 11 sources across every type",
    },
    { e: "close", id: 1 },
    { e: "open", id: 2, kind: "write", round: 0 },
    { e: "phase", name: "write" },
    {
      e: "answer",
      t: "每种类型都在来源栏里各就各位:图片带分辨率[2]、视频在封面里就能播[3]、文件与种子分得开[4][5]、音乐直接放[6]、论文带 PDF/HTML/DOI[7]、包看版本许可证[8]、代码是代码块[9]、地图是真实坐标[10]。",
    },
    { e: "close", id: 2 },
    settled(usage(5210, 210, 240, 2048)),
  ],
};
