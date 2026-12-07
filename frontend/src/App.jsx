import TelemetryPanel from "./components/TelemetryPanel";
import React, { useState, useEffect, useRef } from 'react';
import { 
  AlertTriangle, 
  Map, 
  Navigation, 
  MapPin, 
  StopCircle, 
  Mic, 
  Send, 
  Sun, 
  Moon,
  Bot
} from 'lucide-react';

export default function App() {
  // --- State Management ---
  const [isHC, setIsHC] = useState(false); // High Contrast mode
  const [step, setStep] = useState(0); // 0: Idle, 1: Summoning, 2: En Route, 3: Guiding, 4: Arrived
  const [alertMsg, setAlertMsg] = useState(null);
  const [isHalted, setIsHalted] = useState(false);
  const [inputText, setInputText] = useState('');
  const [messages, setMessages] = useState([
    { id: 1, sender: 'robot', text: "Hello! I'm Pawvigate. Do you need a guide around campus? Summon me or select a destination." }
  ]);
  
  const chatEndRef = useRef(null);

  // --- Helpers for Theme Styling ---
  // We use functions to return dynamic Tailwind classes based on the High Contrast (HC) toggle.
  const theme = {
    bg: isHC ? 'bg-black' : 'bg-slate-50',
    panelBg: isHC ? 'bg-gray-900 border-2 border-yellow-400' : 'bg-white border border-slate-200 shadow-sm',
    textMain: isHC ? 'text-white' : 'text-slate-800',
    textMuted: isHC ? 'text-gray-300' : 'text-slate-500',
    accent: isHC ? 'bg-yellow-400 text-black hover:bg-yellow-300' : 'bg-blue-600 text-white hover:bg-blue-700',
    accentBorder: isHC ? 'border-yellow-400' : 'border-blue-200',
    robotBubble: isHC ? 'bg-gray-800 text-yellow-400 border border-yellow-400' : 'bg-white text-slate-700 border border-slate-200',
    userBubble: isHC ? 'bg-yellow-400 text-black' : 'bg-blue-600 text-white',
    inputBg: isHC ? 'bg-gray-900 text-white border-yellow-400' : 'bg-slate-100 text-slate-800 border-slate-200',
  };

  // --- Auto-scroll Chat ---
  useEffect(() => {
    chatEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages]);

  // --- Action Logic ---
  const addMessage = (text, sender) => {
    setMessages(prev => [...prev, { id: Date.now(), sender, text }]);
  };

  const handleSummon = () => {
    if (isHalted) return;
    addMessage("Summoning Pawvigate to my location...", 'user');
    setStep(1);
    setAlertMsg("Connecting to GNSS...");
    
    setTimeout(() => {
      if (isHalted) return;
      setStep(2);
      setAlertMsg("Navigating around pedestrian traffic...");
      
      setTimeout(() => {
        if (isHalted) return;
        setStep(0);
        setAlertMsg(null);
        addMessage("I have arrived at your location! Where would you like to go?", 'robot');
      }, 4000);
    }, 2000);
  };

  const handleNavigate = (dest) => {
    if (isHalted) return;
    addMessage(`Take me to the ${dest}`, 'user');
    setStep(3);
    setAlertMsg(`Calculating A* route to ${dest}...`);

    setTimeout(() => {
      if (isHalted) return;
      setAlertMsg("Yielding to crosswalk traffic...");
      
      setTimeout(() => {
        if (isHalted) return;
        setStep(4);
        setAlertMsg(null);
        addMessage(`We have safely arrived at the ${dest}. Have a great day!`, 'robot');
        
        setTimeout(() => setStep(0), 3000); // Reset after a moment
      }, 3000);
    }, 2000);
  };

  const handleEmergencyHalt = () => {
    setIsHalted(true);
    setAlertMsg("EMERGENCY HALT TRIGGERED. MOTORS LOCKED.");
    addMessage("STOPPING ROBOT.", 'user');
  };

  const handleResume = () => {
    setIsHalted(false);
    setAlertMsg("System resumed.");
    setTimeout(() => setAlertMsg(null), 2000);
    setStep(0);
    addMessage("System resumed. Awaiting new command.", 'robot');
  };

  const handleChatSubmit = (e) => {
    e.preventDefault();
    if (!inputText.trim()) return;
    addMessage(inputText, 'user');
    setInputText('');
    
    // Simple mock responses
    setTimeout(() => {
      addMessage("I can guide you. Please use the quick destination buttons or the Summon button for testing.", 'robot');
    }, 1000);
  };

  return (
    <div className={`flex items-center justify-center min-h-screen w-full m-0 overflow-hidden ${isHC ? 'bg-gray-900' : 'bg-gray-200'} font-sans`}>
      
      {/* Mobile Device Container */}
      <div className={`w-full h-[100dvh] sm:h-[90vh] max-w-md flex flex-col relative overflow-hidden sm:rounded-[2.5rem] sm:shadow-2xl sm:border-[8px] sm:border-slate-800 ${theme.bg} transition-colors duration-300`}>
        
        {/* HEADER */}
        <header className={`${isHC ? 'bg-black border-b-4 border-yellow-400' : 'bg-blue-600'} text-white pt-12 pb-4 px-5 z-20 flex-shrink-0 rounded-b-3xl shadow-lg transition-colors duration-300`}>
          <div className="flex justify-between items-center mb-2">
            <div className="flex items-center space-x-3">
              <div className={`w-10 h-10 rounded-full flex items-center justify-center shadow-inner ${isHC ? 'bg-yellow-400 text-black' : 'bg-white text-blue-600'}`}>
                <Bot size={24} strokeWidth={2.5} />
              </div>
              <div>
                <h1 className="text-xl font-extrabold tracking-tight">Pawvigate</h1>
                <p className={`text-xs font-medium ${isHC ? 'text-yellow-400' : 'text-blue-100'}`}>Autonomous Campus Guide</p>
              </div>
            </div>
            
            {/* Theme Toggle */}
            <button 
              onClick={() => setIsHC(!isHC)}
              className={`p-2 rounded-full border-2 ${isHC ? 'border-yellow-400 text-yellow-400' : 'border-blue-300 text-blue-100 hover:bg-blue-500'} transition-all`}
              aria-label="Toggle High Contrast"
            >
              {isHC ? <Sun size={20} /> : <Moon size={20} />}
            </button>
          </div>
        </header>

        {/* TELEMETRY ALERT BANNER */}
        {alertMsg && (
          <div className={`w-full p-3 font-bold text-sm flex items-center justify-center space-x-2 animate-pulse z-30 shadow-md ${isHalted ? 'bg-red-600 text-white' : (isHC ? 'bg-yellow-400 text-black' : 'bg-amber-400 text-amber-950')}`}>
            <AlertTriangle size={18} />
            <span className="uppercase tracking-wider">{alertMsg}</span>
          </div>
        )}

        {/* MAIN SCROLLABLE AREA */}
        <main className="flex-1 overflow-y-auto no-scrollbar flex flex-col relative z-10 pb-24">
          
          {/* MAP SECTION */}
          <div className={`w-full h-48 relative overflow-hidden flex-shrink-0 ${isHC ? 'bg-gray-800' : 'bg-slate-200 border-b border-slate-300'}`}>
            {/* Grid Pattern */}
            <div className="absolute inset-0 opacity-20" style={{ backgroundImage: 'radial-gradient(circle at 2px 2px, currentColor 1px, transparent 0)', backgroundSize: '16px 16px', color: isHC ? 'white' : 'black' }}></div>
            
            {/* SVG Path Route Simulation */}
            <svg className="absolute inset-0 w-full h-full" viewBox="0 0 100 100" preserveAspectRatio="none">
              <path 
                d="M 10 90 Q 30 90 40 60 T 90 20" 
                fill="none" 
                stroke={isHC ? '#facc15' : '#3b82f6'} 
                strokeWidth="3" 
                strokeDasharray="6,4"
                className="opacity-60"
              />
              {/* Robot Blip */}
              <circle 
                cx={step === 0 ? 10 : step === 1 ? 20 : step === 2 ? 40 : step === 3 ? 70 : 90} 
                cy={step === 0 ? 90 : step === 1 ? 90 : step === 2 ? 60 : step === 3 ? 30 : 20} 
                r="4" 
                fill={isHC ? '#facc15' : '#2563eb'} 
                className="transition-all duration-1000 ease-in-out" 
              />
            </svg>
            <div className={`absolute top-2 left-2 px-2 py-1 rounded text-[10px] font-bold uppercase tracking-wider ${isHC ? 'bg-black text-yellow-400 border border-yellow-400' : 'bg-white/80 text-slate-600 backdrop-blur-sm shadow-sm'}`}>
              Live Map Feed
            </div>
          </div>

          {/* STATUS FUNNEL */}
          <div className={`w-full p-4 flex justify-between items-center relative ${isHC ? 'bg-gray-900 border-b-2 border-gray-800' : 'bg-white border-b border-slate-100'}`}>
             <div className="absolute top-1/2 left-8 right-8 h-1 -translate-y-1/2 bg-gray-300 rounded z-0 opacity-30"></div>
             
             {[
               { id: 1, label: 'Summon' },
               { id: 2, label: 'En Route' },
               { id: 3, label: 'Guiding' },
               { id: 4, label: 'Arrived' }
             ].map((s) => {
               const isActive = step === s.id;
               const isPast = step > s.id && step !== 0;
               return (
                 <div key={s.id} className="relative z-10 flex flex-col items-center">
                   <div className={`w-6 h-6 rounded-full flex items-center justify-center border-2 transition-colors duration-300 ${
                     isActive ? (isHC ? 'bg-yellow-400 border-yellow-400 text-black shadow-[0_0_10px_#facc15]' : 'bg-blue-600 border-blue-600 text-white shadow-[0_0_10px_#3b82f6]') : 
                     isPast ? (isHC ? 'bg-yellow-400/50 border-yellow-400' : 'bg-blue-600/50 border-blue-600') :
                     (isHC ? 'bg-black border-gray-600' : 'bg-white border-slate-300')
                   }`}>
                     {isActive && <div className={`w-2 h-2 rounded-full ${isHC ? 'bg-black' : 'bg-white'} animate-pulse`} />}
                   </div>
                   <span className={`text-[10px] mt-1 font-bold ${isActive ? (isHC ? 'text-yellow-400' : 'text-blue-600') : theme.textMuted}`}>
                     {s.label}
                   </span>
                 </div>
               );
             })}
          </div>

          {/* EMERGENCY HALT BUTTON */}
          <div className="px-5 pt-4 pb-2 w-full">
            {!isHalted ? (
              <button 
                onClick={handleEmergencyHalt}
                className="w-full bg-red-600 hover:bg-red-700 active:bg-red-800 text-white font-black text-lg py-4 rounded-2xl shadow-[0_4px_0_#991b1b] active:shadow-[0_0px_0_#991b1b] active:translate-y-1 transition-all flex items-center justify-center space-x-2 border-2 border-red-800"
              >
                <StopCircle size={28} />
                <span>EMERGENCY HALT</span>
              </button>
            ) : (
              <button 
                onClick={handleResume}
                className={`w-full font-black text-lg py-4 rounded-2xl border-2 transition-all flex items-center justify-center space-x-2 ${isHC ? 'bg-black text-yellow-400 border-yellow-400' : 'bg-green-600 text-white border-green-800 shadow-[0_4px_0_#166534] active:shadow-[0_0_0] active:translate-y-1'}`}
              >
                <span>RESUME SYSTEM</span>
              </button>
            )}
          </div>

          {/* ACTION BUTTONS (Only show if idle) */}
          {step === 0 && !isHalted && (
            <div className="px-5 py-2 w-full flex flex-col space-y-3 animate-in fade-in slide-in-from-bottom-4">
              <button 
                onClick={handleSummon}
                className={`w-full py-4 rounded-2xl font-bold text-lg flex items-center justify-center space-x-2 shadow-lg transition-transform active:scale-95 ${theme.accent}`}
              >
                <MapPin size={22} />
                <span>Summon Pawvigate</span>
              </button>

              <div className={`p-4 rounded-2xl ${theme.panelBg}`}>
                <h3 className={`text-xs font-bold uppercase tracking-wider mb-3 ${theme.textMuted}`}>Quick Destinations</h3>
                <div className="grid grid-cols-2 gap-2">
                  {['Aderhold', 'Classroom South', 'Library', 'Student Center'].map((dest) => (
                    <button 
                      key={dest}
                      onClick={() => handleNavigate(dest)}
                      className={`text-sm font-semibold py-3 px-2 rounded-xl text-center border-2 transition-colors active:scale-95 ${
                        isHC ? 'bg-black text-white border-gray-700 hover:border-yellow-400' : 'bg-slate-50 text-slate-700 border-transparent hover:border-blue-300 hover:bg-blue-50'
                      }`}
                    >
                      {dest}
                    </button>
                  ))}
                </div>
              </div>
            </div>
          )}

          {/* CHAT MESSAGES */}
          <div className="flex-1 p-5 flex flex-col space-y-4">
            {messages.map((msg) => (
              <div key={msg.id} className={`flex flex-col max-w-[85%] ${msg.sender === 'user' ? 'ml-auto items-end' : 'items-start'}`}>
                <div className={`p-3.5 rounded-2xl text-sm leading-relaxed font-medium ${
                  msg.sender === 'user' ? `${theme.userBubble} rounded-tr-sm` : `${theme.robotBubble} rounded-tl-sm shadow-sm`
                }`}>
                  {msg.text}
                </div>
              </div>
            ))}
            <div ref={chatEndRef} />
          </div>

        </main>

        {/* BOTTOM INPUT AREA */}
        <footer className={`absolute bottom-0 w-full p-4 pb-6 sm:pb-4 z-20 border-t ${isHC ? 'bg-black border-yellow-400' : 'bg-white border-slate-200 shadow-[0_-4px_20px_rgba(0,0,0,0.05)]'}`}>
          <form onSubmit={handleChatSubmit} className="flex items-center space-x-2">
            
            <button type="button" className={`flex-shrink-0 w-12 h-12 rounded-full flex items-center justify-center border-2 transition-colors ${
              isHC ? 'bg-black border-yellow-400 text-yellow-400 hover:bg-gray-900' : 'bg-slate-100 border-transparent text-slate-600 hover:bg-slate-200'
            }`}>
              <Mic size={22} />
            </button>

            <div className={`flex-1 flex items-center px-4 h-12 rounded-full border-2 focus-within:ring-2 focus-within:ring-offset-1 transition-all ${
              isHC ? 'bg-black border-gray-700 text-white focus-within:border-yellow-400 focus-within:ring-yellow-400 ring-offset-black' : 'bg-slate-100 border-transparent text-slate-800 focus-within:border-blue-500 focus-within:ring-blue-500'
            }`}>
              <input 
                type="text" 
                value={inputText}
                onChange={(e) => setInputText(e.target.value)}
                placeholder="Ask for directions..." 
                className={`w-full bg-transparent border-none focus:outline-none py-2 text-sm font-medium ${isHC ? 'placeholder-gray-500 text-white' : 'placeholder-slate-400 text-slate-800'}`}
              />
            </div>

            <button type="submit" disabled={!inputText.trim()} className={`flex-shrink-0 w-12 h-12 rounded-full flex items-center justify-center shadow-md transition-all ${
              !inputText.trim() ? (isHC ? 'bg-gray-800 text-gray-600' : 'bg-slate-200 text-slate-400') : theme.accent
            }`}>
              <Send size={20} className="ml-1" />
            </button>
          </form>
        </footer>

      </div> 

      <div className="fixed bottom-24 right-4 z-[1000]">
        <TelemetryPanel targetHeading={45} />
      </div>
    </div>
  );
}