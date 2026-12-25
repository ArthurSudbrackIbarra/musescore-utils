import { useEffect, useState } from 'preact/hooks';
import { Library } from './Library';
import { SongScreen } from './SongScreen';

// The address after "#" says which screen is up, so Android's back button works:
//   #/            the library
//   #/song/<id>   one song
function route(): { songId: string | null; fresh: boolean } {
  const found = /^#\/song\/([\w-]+)(\?new)?/.exec(location.hash);
  return { songId: found ? found[1] : null, fresh: Boolean(found?.[2]) };
}

export function App() {
  const [at, setAt] = useState(route);
  useEffect(() => {
    const onChange = () => setAt(route());
    addEventListener('hashchange', onChange);
    return () => removeEventListener('hashchange', onChange);
  }, []);
  return at.songId ? <SongScreen key={at.songId} id={at.songId} fresh={at.fresh} /> : <Library />;
}
