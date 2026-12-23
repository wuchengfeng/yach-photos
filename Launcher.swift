import AppKit
import WebKit

let root=Bundle.main.resourceURL!
final class Grip:NSTextField {
    override func mouseDown(with event:NSEvent){window?.performDrag(with:event)}
}
final class App:NSObject,NSApplicationDelegate,WKScriptMessageHandlerWithReply,WKNavigationDelegate {
    var win:NSWindow!
    var pin:NSPanel!
    var web:WKWebView!
    var child:Process?
    var input:FileHandle?
    var serial=0
    typealias Reply=(Any?,String?)->Void
    var waiting=[Int:Reply]()
    func start() throws {
        #if arch(arm64)
        let arch="aarch64"
        #else
        let arch="x86_64"
        #endif
        let proc=Process(), req=Pipe(), res=Pipe()
        proc.executableURL=root.appendingPathComponent(arch+"/bin/python3.12")
        proc.arguments=["-E","-s","-B","-u",root.appendingPathComponent("src/bridge.py").path]
        proc.currentDirectoryURL=root
        proc.standardInput=req;proc.standardOutput=res
        try proc.run()
        input=req.fileHandleForWriting
        child=proc
        DispatchQueue.global().async {
            var buffer=Data()
            let out=res.fileHandleForReading
            while true {
                let data=out.availableData
                if data.isEmpty {break}
                buffer.append(data)
                while let end=buffer.firstIndex(of:10) {
                    let line=buffer[..<end]
                    buffer.removeSubrange(...end)
                    guard let a=try? JSONSerialization.jsonObject(with:line) as? [Any],a.count==2,let n=a[0] as? Int else {continue}
                    DispatchQueue.main.async {self.waiting.removeValue(forKey:n)?(a[1],nil)}
                }
            }
            DispatchQueue.main.async {
                self.child=nil;self.input=nil
                for callback in self.waiting.values {callback(nil,"读取进程已结束，请刷新")}
                self.waiting.removeAll()
            }
        }
    }
    func userContentController(_ controller:WKUserContentController,didReceive message:WKScriptMessage,replyHandler:@escaping Reply){
        guard message.frameInfo.isMainFrame,message.webView===web,web.url?.isFileURL==true,
              let body=message.body as? [String:Any] else {replyHandler(nil,"无效请求");return}
        do {
            if child==nil {try start()}
            serial+=1
            var data=try JSONSerialization.data(withJSONObject:[serial,body])
            data.append(10)
            try input?.write(contentsOf:data)
            waiting[serial]=replyHandler
        }catch{replyHandler(nil,"无法启动本机读图服务，请重新安装")}
    }
    func webView(_ view:WKWebView,decidePolicyFor action:WKNavigationAction,decisionHandler:@escaping (WKNavigationActionPolicy)->Void){
        decisionHandler(action.request.url?.path==root.appendingPathComponent("src/gallery.html").path ? .allow:.cancel)
    }
    func applicationDidFinishLaunching(_ note:Notification){
        let bar=NSMenu()
        let menu=NSMenu(title:"知音楼存图")
        menu.addItem(withTitle:"批量存图",action:#selector(show),keyEquivalent:"i").target=self
        menu.addItem(withTitle:"关闭窗口",action:#selector(NSWindow.performClose(_:)),keyEquivalent:"w")
        menu.addItem(withTitle:"退出知音楼存图",action:#selector(NSApplication.terminate(_:)),keyEquivalent:"q")
        bar.addItem(withTitle:"知音楼存图",action:nil,keyEquivalent:"").submenu=menu
        let edit=NSMenu(title:"编辑")
        for (name,key,sel) in [("复制","c","copy:"),("粘贴","v","paste:"),("全选","a","selectAll:"),("剪切","x","cut:")]{
            edit.addItem(withTitle:name,action:NSSelectorFromString(sel),keyEquivalent:key)
        }
        bar.addItem(withTitle:"编辑",action:nil,keyEquivalent:"").submenu=edit
        NSApp.mainMenu=bar
        let f=NSScreen.main!.visibleFrame
        win=NSWindow(contentRect:NSMakeRect(0,0,min(1060,f.width*0.94),min(735,f.height*0.9)),styleMask:[.titled,.resizable,.closable,.miniaturizable],backing:.buffered,defer:false)
        win.title="知音楼存图";win.isReleasedWhenClosed=false;win.minSize=NSSize(width:760,height:490);win.center()
        win.setFrameAutosaveName("Photos")
        let config=WKWebViewConfiguration()
        config.websiteDataStore = .nonPersistent()
        config.userContentController.addScriptMessageHandler(self,contentWorld:.page,name:"photos")
        web=WKWebView(frame:win.contentView!.bounds,configuration:config)
        web.navigationDelegate=self;win.contentView=web
        let src=root.appendingPathComponent("src")
        web.loadFileURL(src.appendingPathComponent("gallery.html"),allowingReadAccessTo:src)
        pin=NSPanel(contentRect:NSMakeRect(f.maxX-170,f.minY+210,144,40),styleMask:[.borderless,.nonactivatingPanel],backing:.buffered,defer:false)
        pin.isFloatingPanel=true;pin.hidesOnDeactivate=false;pin.collectionBehavior=[.canJoinAllSpaces,.fullScreenAuxiliary]
        pin.backgroundColor = .clear;pin.isOpaque=false
        let v=pin.contentView!
        v.wantsLayer=true;v.layer?.cornerRadius=20;v.layer?.backgroundColor=NSColor(calibratedRed:0.07,green:0.12,blue:0.21,alpha:0.98).cgColor
        let b=NSButton(title:"▧ 批量存图",target:self,action:#selector(show))
        b.frame=NSMakeRect(23,0,114,40);b.isBordered=false;b.font = .boldSystemFont(ofSize:15);b.contentTintColor = .systemTeal
        v.addSubview(b)
        let grip=Grip(labelWithString:"⠿");grip.textColor = .lightGray;grip.frame=NSMakeRect(10,10,18,20);v.addSubview(grip)
        pin.setFrameAutosaveName("PhotosPin")
        NSWorkspace.shared.notificationCenter.addObserver(self,selector:#selector(updatePin),name:NSWorkspace.didActivateApplicationNotification,object:nil)
        updatePin()
        win.makeKeyAndOrderFront(nil);NSApp.activate(ignoringOtherApps:true)
    }
    @objc func updatePin(){
        if NSWorkspace.shared.frontmostApplication?.bundleIdentifier=="com.tal.yach.mac" {pin.orderFrontRegardless()}else{pin.orderOut(nil)}
    }
    @objc func show(){
        if win.isMiniaturized {win.deminiaturize(nil)}
        win.makeKeyAndOrderFront(nil);NSApp.activate(ignoringOtherApps:true)
        web.evaluateJavaScript("window.reloadGallery?.()")
    }
    func applicationShouldHandleReopen(_ sender:NSApplication,hasVisibleWindows flag:Bool)->Bool{show();return false}
    func applicationWillTerminate(_ notification:Notification){try? input?.close()}
}
signal(SIGPIPE,SIG_IGN)
let app=NSApplication.shared
let controller=App()
app.delegate=controller
app.setActivationPolicy(.regular)
app.run()
