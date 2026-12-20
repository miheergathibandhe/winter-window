import { useEffect, useRef, useState } from 'react';
import { MapPin } from 'lucide-react';
import { fetchCities } from '../api';

export default function CitySearchInput({ id, label, value, placeholder, onChange, onSelect }) {
  const [suggestions, setSuggestions] = useState([]);
  const [open, setOpen] = useState(false);
  const [activeIndex, setActiveIndex] = useState(-1);
  const wrapRef = useRef(null);
  const listboxId = `${id}-listbox`;

  useEffect(() => {
    const trimmed = value.trim();
    if (trimmed.length < 2) {
      setSuggestions([]);
      setActiveIndex(-1);
      return undefined;
    }
    const controller = new AbortController();
    const timer = setTimeout(async () => {
      try {
        const res = await fetchCities(trimmed, { signal: controller.signal });
        if (controller.signal.aborted) return;
        setSuggestions(res.cities || []);
        setActiveIndex(-1);
      } catch {
        if (!controller.signal.aborted) setSuggestions([]);
      }
    }, 220);
    return () => {
      clearTimeout(timer);
      controller.abort();
    };
  }, [value]);

  useEffect(() => {
    function onDocClick(e) {
      if (wrapRef.current && !wrapRef.current.contains(e.target)) {
        setOpen(false);
      }
    }
    document.addEventListener('mousedown', onDocClick);
    return () => document.removeEventListener('mousedown', onDocClick);
  }, []);

  function choose(item) {
    setOpen(false);
    setActiveIndex(-1);
    onSelect(item);
  }

  function handleKeyDown(e) {
    if (!open || suggestions.length === 0) return;
    if (e.key === 'ArrowDown') {
      e.preventDefault();
      setActiveIndex((idx) => (idx + 1) % suggestions.length);
    } else if (e.key === 'ArrowUp') {
      e.preventDefault();
      setActiveIndex((idx) => (idx <= 0 ? suggestions.length - 1 : idx - 1));
    } else if (e.key === 'Enter' && activeIndex >= 0) {
      e.preventDefault();
      choose(suggestions[activeIndex]);
    } else if (e.key === 'Escape') {
      setOpen(false);
    }
  }

  const showMenu = open && suggestions.length > 0;

  return (
    <div className="city-input-wrap" ref={wrapRef}>
      <label htmlFor={id} className="sr-only">
        {label}
      </label>
      <MapPin size={17} strokeWidth={1.7} className="input-icon" aria-hidden="true" />
      <input
        id={id}
        type="text"
        role="combobox"
        aria-autocomplete="list"
        aria-expanded={showMenu}
        aria-controls={listboxId}
        aria-activedescendant={activeIndex >= 0 ? `${id}-option-${activeIndex}` : undefined}
        value={value}
        placeholder={placeholder}
        autoComplete="off"
        onFocus={() => setOpen(true)}
        onChange={(e) => {
          onChange(e.target.value);
          setOpen(true);
        }}
        onKeyDown={handleKeyDown}
      />
      {showMenu && (
        <ul id={listboxId} className="suggestions-menu" role="listbox" aria-label={`${label} suggestions`}>
          {suggestions.map((item, index) => (
            <li key={`${item.name}-${item.latitude}-${item.longitude}`} role="presentation">
              <button
                type="button"
                id={`${id}-option-${index}`}
                role="option"
                aria-selected={index === activeIndex}
                className={`suggestion-btn ${index === activeIndex ? 'is-active' : ''}`}
                onMouseEnter={() => setActiveIndex(index)}
                onClick={() => choose(item)}
              >
                <span className="suggestion-name">{item.name}</span>
                <span className="suggestion-region">{item.admin1 || 'India'}</span>
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
